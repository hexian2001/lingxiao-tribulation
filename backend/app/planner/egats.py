"""EGATS-lite Planner（PentestGPT V2 启发版）：
- LLM 给出初始攻击树（root + 高层步骤）
- DAG Executor 跑 ready 节点
- Replanner 周期触发，把 Blackboard 最新 evidence 喂给 LLM，
  允许它增加子节点 / 提升优先级 / 标记 skip
- 选择策略：拓扑就绪节点中按 UCB1 + difficulty 折扣排序
"""
from __future__ import annotations

import json
import logging
import math
from typing import Any, Optional

from app.blackboard import Blackboard
from app.core.config import get_settings
from app.core.schemas import (
    PlanGraph,
    Step,
    StepKind,
    StepStatus,
)
from app.llm import get_llm
from app.planner.dag import DAGOps

logger = logging.getLogger("lx.planner")


SYSTEM_PROMPT = """You are EGATS-Planner, a senior offensive-security planner that builds an evidence-guided attack tree for ONE target.

Output STRICT JSON, no prose. Schema:
{
  "rationale": "<1-3 sentence overall plan>",
  "steps": [
    {
      "title": "Recon: full TCP scan",
      "kind": "recon|enumerate|exploit|post|report",
      "rationale": "why this step",
      "agent_role": "recon|enumerator|exploiter|reporter",
      "suggested_tools": ["nmap","curl","sqlmap","jwt"],
      "inputs": {"target": "<host:port>"},
      "depends_on_titles": [],
      "difficulty": 0.2
    }
  ]
}

RULES:
- ALWAYS start with: a recon step that fetches the root page (/) AND /robots.txt to read author hints. Many labs put hints in plain text on the index page.
- Pick agent_role from: recon (mapping/scanning), enumerator (deep surface analysis), exploiter (turn vuln into evidence/flag), reporter (final summary).
- Reuse existing steps via depends_on_titles when ordering matters.
- Initial tree must have 4-7 steps and MUST include AT LEAST ONE exploit-kind step that attempts to capture the flag — never stop at recon/enumerate.
- For web vuln targets, write an explicit exploit step naming the vuln class you suspect (SQLi / SSTI / LFI / IDOR / CmdInjection). The replanner will refine later.
- difficulty in [0,1]. Easy probes near 0.1, RCE chain near 0.7.
- ALWAYS end with one reporter step depending on the final exploit.
"""


REPLAN_PROMPT = """You are EGATS-Replanner. Given the current attack tree and Blackboard evidence, decide what to do next.

Output STRICT JSON, no prose:
{
  "rationale": "...",
  "add_steps": [ {same schema as planner step} ],
  "skip_step_ids": ["S-..."],
  "boost_step_ids": ["S-..."]
}

RULES:
- Only ADD steps when evidence reveals a new branch worth exploring (e.g., new endpoint, leaked secret).
- SKIP steps that are now obviously useless given evidence.
- BOOST steps that should run sooner.
- Be conservative: prefer add_steps:[] over noise. Max 3 new steps per replan.
"""


class EGATSPlanner:
    def __init__(self, blackboard: Blackboard, *, run_id: str) -> None:
        self.bb = blackboard
        self.run_id = run_id
        self.llm = get_llm()
        self.settings = get_settings()

    # ---- initial plan ----
    async def initial_plan(self, *, goal: str, target: str) -> PlanGraph:
        msgs = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "goal": goal,
                        "target": target,
                        "available_tools": ["nmap", "curl", "sqlmap", "nikto",
                                            "gobuster", "jwt", "http", "shell"],
                        "agent_roles": ["recon", "enumerator",
                                        "exploiter", "reporter"],
                    },
                    ensure_ascii=False,
                ),
            },
        ]
        try:
            data = await self.llm.chat_json(msgs, temperature=0.3)
        except Exception as e:  # noqa: BLE001
            logger.error("initial plan failed, using fallback: %s", e)
            data = _fallback_plan(target)

        plan = PlanGraph(goal=goal, target=target)
        ops = DAGOps(plan)
        title_to_id: dict[str, str] = {}
        for raw in data.get("steps", []) or []:
            kind_raw = (raw.get("kind") or "exploit").lower()
            kind = StepKind(kind_raw) if kind_raw in StepKind._value2member_map_ else StepKind.exploit
            depends_titles = raw.get("depends_on_titles") or []
            parents = [title_to_id[t] for t in depends_titles if t in title_to_id]
            step = Step(
                title=str(raw.get("title", "step"))[:120],
                kind=kind,
                rationale=str(raw.get("rationale", ""))[:600],
                agent_role=str(raw.get("agent_role", "exploiter")),
                suggested_tools=list(raw.get("suggested_tools") or []),
                inputs=dict(raw.get("inputs") or {"target": target}),
                difficulty=float(raw.get("difficulty", 0.5)),
            )
            ops.add_step(step, parents=parents)
            title_to_id[step.title] = step.id
        if not plan.steps:
            # safety net
            data = _fallback_plan(target)
            for raw in data["steps"]:
                step = Step(
                    title=raw["title"],
                    kind=StepKind(raw["kind"]),
                    agent_role=raw["agent_role"],
                    suggested_tools=raw["suggested_tools"],
                    inputs={"target": target},
                    rationale=raw.get("rationale", ""),
                    difficulty=raw.get("difficulty", 0.4),
                )
                parents = [title_to_id[t] for t in raw.get("depends_on_titles", []) if t in title_to_id]
                DAGOps(plan).add_step(step, parents=parents)
                title_to_id[step.title] = step.id
        return plan

    # ---- selection (UCB1 + difficulty discount) ----
    def select_next(self, plan: PlanGraph) -> Optional[Step]:
        ops = DAGOps(plan)
        ready = ops.ready_steps()
        if not ready:
            return None
        # treat each step's "visits" as MCTS-style; tree is shallow so plain UCB
        total_visits = sum(s.visits for s in plan.steps.values()) or 1
        c = self.settings.planner_ucb_c

        def score(s: Step) -> float:
            exploit = s.value / max(s.visits, 1)
            explore = c * math.sqrt(math.log(total_visits + 1) / max(s.visits, 1))
            difficulty_penalty = 0.6 * s.difficulty
            return exploit + explore - difficulty_penalty

        ready.sort(key=score, reverse=True)
        return ready[0]

    # ---- replan ----
    async def replan(self, plan: PlanGraph) -> dict[str, Any]:
        digest = self.bb.to_prompt_digest()
        snap = {
            "goal": plan.goal,
            "target": plan.target,
            "steps": [
                {
                    "id": s.id,
                    "title": s.title,
                    "status": s.status.value,
                    "kind": s.kind.value,
                    "depends_on": s.depends_on,
                    "output_summary": s.output_summary[:240],
                }
                for s in plan.steps.values()
            ],
        }
        msgs = [
            {"role": "system", "content": REPLAN_PROMPT},
            {
                "role": "user",
                "content": "PLAN:\n" + json.dumps(snap, ensure_ascii=False)
                + "\n\nEVIDENCE:\n" + digest,
            },
        ]
        try:
            data = await self.llm.chat_json(msgs, temperature=0.3)
        except Exception as e:  # noqa: BLE001
            logger.warning("replan failed: %s", e)
            return {"rationale": "replan_skipped", "add_steps": [],
                    "skip_step_ids": [], "boost_step_ids": []}

        ops = DAGOps(plan)
        title_to_id = {s.title: s.id for s in plan.steps.values()}
        for raw in (data.get("add_steps") or [])[:3]:
            kind_raw = (raw.get("kind") or "exploit").lower()
            kind = StepKind(kind_raw) if kind_raw in StepKind._value2member_map_ else StepKind.exploit
            parents = [title_to_id[t] for t in (raw.get("depends_on_titles") or []) if t in title_to_id]
            step = Step(
                title=str(raw.get("title", "step"))[:120],
                kind=kind,
                rationale=str(raw.get("rationale", ""))[:600],
                agent_role=str(raw.get("agent_role", "exploiter")),
                suggested_tools=list(raw.get("suggested_tools") or []),
                inputs=dict(raw.get("inputs") or {"target": plan.target}),
                difficulty=float(raw.get("difficulty", 0.5)),
            )
            ops.add_step(step, parents=parents)
            title_to_id[step.title] = step.id
        for sid in data.get("skip_step_ids") or []:
            if sid in plan.steps and plan.steps[sid].status == StepStatus.pending:
                plan.steps[sid].status = StepStatus.skipped
        for sid in data.get("boost_step_ids") or []:
            if sid in plan.steps:
                plan.steps[sid].value += 1.0  # nudge UCB exploit term
        return data


def _fallback_plan(target: str) -> dict[str, Any]:
    return {
        "rationale": "fallback baseline plan",
        "steps": [
            {"title": "Recon: HTTP banner & paths",
             "kind": "recon", "agent_role": "recon",
             "suggested_tools": ["curl", "nmap"],
             "rationale": "map surface", "difficulty": 0.2,
             "depends_on_titles": []},
            {"title": "Enumerate parameters and forms",
             "kind": "enumerate", "agent_role": "enumerator",
             "suggested_tools": ["curl", "gobuster"],
             "rationale": "find params", "difficulty": 0.3,
             "depends_on_titles": ["Recon: HTTP banner & paths"]},
            {"title": "Probe top web vulns (sqli/ssti/lfi/cmd/jwt)",
             "kind": "exploit", "agent_role": "exploiter",
             "suggested_tools": ["sqlmap", "curl", "jwt"],
             "rationale": "drive flag capture", "difficulty": 0.6,
             "depends_on_titles": ["Enumerate parameters and forms"]},
            {"title": "Report: summarize findings",
             "kind": "report", "agent_role": "reporter",
             "suggested_tools": [],
             "rationale": "wrap up", "difficulty": 0.1,
             "depends_on_titles": ["Probe top web vulns (sqli/ssti/lfi/cmd/jwt)"]},
        ],
    }
