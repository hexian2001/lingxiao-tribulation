"""Agent 基类 + 4 个角色（recon / enumerator / exploiter / reporter）。
每个 Agent 拿到一个 Step，配合 Blackboard 当前 evidence 跟 LLM 对话，
LLM 决定调用哪些 typed tool；产出写回 Blackboard，并写入 step.output_summary。
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

from app.blackboard import Blackboard
from app.core.schemas import (
    Confidence,
    Fact,
    FactKind,
    Intent,
    Step,
)
from app.llm import get_llm
from app.tools import call_tool, list_tools

logger = logging.getLogger("lx.agent")


AgentEmit = Callable[[str, dict[str, Any]], Awaitable[None]]


@dataclass
class AgentContext:
    run_id: str
    target: str
    bb: Blackboard
    emit: AgentEmit
    max_tool_calls: int = 6


SYSTEM_TMPL = """You are {role_title}, a specialized offensive-security agent in a multi-agent pentest pipeline.

ROLE GOAL:
{role_goal}

You operate ONE step at a time. Each turn you choose ONE action:

ACTION JSON SCHEMA (return STRICT JSON, no prose):
{{
  "thought": "<brief reasoning>",
  "action": "tool_call" | "record_fact" | "open_intent" | "finish",
  "tool": "<tool name from registry>",        // when action=tool_call
  "args": {{ ... }},                            // when action=tool_call
  "fact": {{                                    // when action=record_fact
     "kind": "target|surface|vuln|credential|flag|note|error",
     "title": "...", "content": "...",
     "confidence": "confirmed|likely|tentative",
     "tags": ["..."]
  }},
  "intent": {{ "title": "...", "content": "...", "priority": 5 }},  // when action=open_intent
  "summary": "<one-line wrap-up>"               // when action=finish
}}

RULES:
- ALWAYS prefer recording high-signal facts over redundant tool calls.
- A captured `flag{{...}}` MUST be saved as kind=flag with confidence=confirmed and the literal flag in `content`.
- Stop when the step's goal is reached or no useful action remains; return action=finish with a one-line summary.
- Stay scoped to the target host. Never hit external internet.
- Tools available: see TOOL_REGISTRY in user message.
"""


ROLE_DEFS = {
    "recon": {
        "title": "Recon-Agent",
        "goal": (
            "Map the target's attack surface. ALWAYS first GET the root path '/' "
            "and any obvious hint files like /robots.txt, /sitemap.xml, /api, /docs. "
            "Read response bodies CAREFULLY — many labs leak vuln class, table names, "
            "or weak-secret hints in plain HTML or comments. Record `target` and "
            "`surface` facts and copy any hint text verbatim into fact.content so "
            "downstream agents can use it."
        ),
    },
    "enumerator": {
        "title": "Enumerator-Agent",
        "goal": (
            "Drill deeper into surfaces: form parameters, query strings, hidden paths, "
            "error messages that hint at vulns. BEFORE bruteforcing credentials or "
            "fuzzing payloads, re-read the homepage hint already in the blackboard — "
            "it often tells you which vuln class to attack and which endpoint to hit. "
            "Record `surface` facts and at least one `vuln` (tentative is fine) when "
            "you have any reflected-input / weak-secret / IDOR signal."
        ),
    },
    "exploiter": {
        "title": "Exploiter-Agent",
        "goal": (
            "Turn suspected vulnerabilities into evidence and CAPTURE THE FLAG. "
            "Use sqlmap / http / jwt / jwt_forge creatively, and craft payloads inline when needed:\n"
            "  - SSTI: try {{config['FLAG']}} or {{config.items()}} via the reflected param.\n"
            "  - LFI: try ?file=../secret/flag.txt and similar traversal patterns.\n"
            "  - JWT-IDOR: do NOT brute-force passwords. The lab hint usually leaks the secret on the homepage. "
            "Call jwt_forge directly: tool=jwt_forge, args={secret:'secret', payload:{sub:1,is_admin:true}}; "
            "then GET /api/notes/1 with Authorization: Bearer <forged>. If id=1 fails, iterate 2..5.\n"
            "  - CmdInjection: append `;cat /tmp/lx_target_cmdi_flag.txt` or `;ls /tmp` to a"
            " vulnerable parameter.\n"
            "When a flag is captured, save it as kind=flag with confidence=confirmed."
        ),
    },
    "reporter": {
        "title": "Reporter-Agent",
        "goal": (
            "Compose a concise pentest summary using ONLY existing blackboard evidence. "
            "No new tool calls (return finish quickly with a 1-2 sentence summary)."
        ),
    },
}


class StepAgent:
    def __init__(self, ctx: AgentContext, role: str) -> None:
        if role not in ROLE_DEFS:
            raise ValueError(f"unknown role {role}")
        self.ctx = ctx
        self.role = role
        self.llm = get_llm()

    def _system_prompt(self) -> str:
        d = ROLE_DEFS[self.role]
        return SYSTEM_TMPL.format(role_title=d["title"], role_goal=d["goal"])

    async def run_step(self, step: Step) -> dict[str, Any]:
        history: list[dict[str, str]] = []
        sys_prompt = self._system_prompt()
        bb_digest = self.ctx.bb.to_prompt_digest()
        tool_registry = json.dumps(list_tools(), ensure_ascii=False)[:3500]
        user0 = (
            f"STEP:\n{json.dumps(step.model_dump(mode='json'), ensure_ascii=False)}\n"
            f"\nTARGET: {self.ctx.target}\n"
            f"\nBLACKBOARD_EVIDENCE:\n{bb_digest}\n"
            f"\nTOOL_REGISTRY: {tool_registry}\n"
            f"\nReply with one JSON action."
        )
        history.append({"role": "user", "content": user0})

        produced_facts: list[str] = []
        summary = ""
        for turn in range(self.ctx.max_tool_calls + 2):
            try:
                action = await self.llm.chat_json(
                    [{"role": "system", "content": sys_prompt}] + history,
                    temperature=0.4,
                )
            except Exception as e:  # noqa: BLE001
                logger.warning("LLM action parse failed: %s", e)
                summary = f"agent llm parse error: {e}"
                break

            await self.ctx.emit("agent.thought", {
                "step_id": step.id, "role": self.role,
                "thought": action.get("thought", "")[:300],
                "action": action.get("action"),
            })

            kind = action.get("action")
            if kind == "tool_call":
                tname = str(action.get("tool", ""))
                args = dict(action.get("args") or {})
                await self.ctx.emit("tool.call", {"step_id": step.id, "tool": tname, "args": args})
                started = time.time()
                result = await call_tool(tname, **args)
                await self.ctx.emit("tool.result", {
                    "step_id": step.id, "tool": tname,
                    "ok": result.ok, "summary": result.summary,
                    "ms": int((time.time() - started) * 1000),
                    "parsed": result.parsed,
                })
                # echo tool result back
                history.append({"role": "assistant", "content": json.dumps(action)})
                history.append({
                    "role": "user",
                    "content": "TOOL_RESULT " + json.dumps(result.to_dict())[:5000],
                })
                # autoextract flags
                for f in result.parsed.get("flags_found", []) or []:
                    fact = await self.ctx.bb.add_simple_fact(
                        FactKind.flag, f"flag captured by {tname}", f,
                        confidence=Confidence.confirmed,
                        tags=["flag", tname],
                        source_step_id=step.id, source_agent=self.role,
                        evidence=[{"type": "tool", "ref": tname, "snippet": result.summary}],
                    )
                    produced_facts.append(fact.id)
                continue

            if kind == "record_fact":
                f = action.get("fact") or {}
                try:
                    fact_kind = FactKind(f.get("kind", "note"))
                    conf = Confidence(f.get("confidence", "likely"))
                    fact = await self.ctx.bb.add_simple_fact(
                        fact_kind,
                        str(f.get("title", "untitled"))[:120],
                        str(f.get("content", ""))[:1500],
                        confidence=conf,
                        tags=list(f.get("tags") or []),
                        source_step_id=step.id, source_agent=self.role,
                    )
                    produced_facts.append(fact.id)
                except Exception as e:  # noqa: BLE001
                    history.append({"role": "user",
                                    "content": f"fact rejected: {e}; retry with valid kind."})
                    continue
                history.append({"role": "assistant", "content": json.dumps(action)})
                history.append({"role": "user", "content": "OK; next action or finish."})
                continue

            if kind == "open_intent":
                it = action.get("intent") or {}
                await self.ctx.bb.add_intent(
                    Intent(
                        title=str(it.get("title", "intent"))[:120],
                        content=str(it.get("content", ""))[:600],
                        priority=int(it.get("priority", 5)),
                    )
                )
                history.append({"role": "assistant", "content": json.dumps(action)})
                history.append({"role": "user", "content": "intent stored; next action or finish."})
                continue

            if kind == "finish":
                summary = str(action.get("summary", ""))[:500]
                break

            # unknown
            history.append({
                "role": "user",
                "content": "unknown action; reply STRICT JSON with action in {tool_call,record_fact,open_intent,finish}.",
            })

        return {"summary": summary or "(agent ended)", "produced_fact_ids": produced_facts}
