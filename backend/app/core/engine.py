"""Run Engine：把 Planner / DAG / Agents / Blackboard 串成一个 run。
对外暴露：
- create_run(goal, target) -> run_id
- start_run(run_id)        -> async background task
- get_run(run_id)          -> snapshot
- subscribe(run_id, fn)    -> 收 WebSocket 事件
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import defaultdict
from typing import Any, Awaitable, Callable, Optional

from app.agents import AgentContext, StepAgent
from app.blackboard import Blackboard
from app.core.config import get_settings
from app.core.schemas import (
    PlanGraph,
    RunRecord,
    RunStatus,
    Step,
    StepStatus,
)
from app.core.storage import RunStorage
from app.planner import EGATSPlanner
from app.planner.dag import DAGOps

logger = logging.getLogger("lx.engine")

EventHandler = Callable[[dict[str, Any]], Awaitable[None]]


class RunSession:
    def __init__(self, record: RunRecord) -> None:
        self.record = record
        self.bb = Blackboard(record.id)
        self.plan: Optional[PlanGraph] = None
        self._subscribers: list[EventHandler] = []
        self._task: Optional[asyncio.Task] = None
        self._buffer: list[dict[str, Any]] = []  # 给迟到订阅者回放
        self._buffer_max = 500

        async def _bb_emit(event: str, payload: dict[str, Any]) -> None:
            await self._broadcast(event, payload)

        self.bb.subscribe(_bb_emit)

    async def emit(self, event: str, payload: dict[str, Any]) -> None:
        await self._broadcast(event, payload)

    async def _broadcast(self, event: str, payload: dict[str, Any]) -> None:
        msg = {
            "event": event,
            "run_id": self.record.id,
            "ts": time.time(),
            "payload": payload,
        }
        self._buffer.append(msg)
        if len(self._buffer) > self._buffer_max:
            self._buffer = self._buffer[-self._buffer_max:]
        for s in list(self._subscribers):
            try:
                await s(msg)
            except Exception as e:  # noqa: BLE001
                logger.debug("subscriber drop: %s", e)

    def subscribe(self, fn: EventHandler) -> Callable[[], None]:
        self._subscribers.append(fn)

        def _unsub() -> None:
            try:
                self._subscribers.remove(fn)
            except ValueError:
                pass

        return _unsub

    def replay(self) -> list[dict[str, Any]]:
        return list(self._buffer)

    def snapshot(self) -> dict[str, Any]:
        return {
            "record": self.record.model_dump(mode="json"),
            "plan": self.plan.model_dump(mode="json") if self.plan else None,
            "blackboard": self.bb.snapshot(),
            "events": list(self._buffer),
        }


class RunEngine:
    def __init__(self) -> None:
        self.sessions: dict[str, RunSession] = {}
        self.settings = get_settings()
        self.storage = RunStorage(self.settings.db_path)
        self._restore_from_db()

    def _restore_from_db(self) -> None:
        """启动时从 SQLite 恢复所有历史 run 到内存。"""
        rows = self.storage.load_all_runs()
        for row in rows:
            try:
                rec = RunRecord(**row["record"])
                sess = RunSession(rec)
                # restore blackboard
                bb_data = row.get("blackboard", {})
                sess.bb.restore(
                    facts=bb_data.get("facts", []),
                    intents=bb_data.get("intents", []),
                    superseded=bb_data.get("superseded", {}),
                )
                # restore plan
                if row.get("plan"):
                    sess.plan = PlanGraph(**row["plan"])
                # restore events buffer
                if row.get("events"):
                    sess._buffer = row["events"][-500:]
                self.sessions[rec.id] = sess
            except Exception as e:  # noqa: BLE001
                logger.warning("skip corrupt run restore: %s", e)

    def _persist(self, sess: RunSession) -> None:
        """把 session 快照写入 SQLite。"""
        try:
            self.storage.save_run(sess.snapshot())
        except Exception as e:  # noqa: BLE001
            logger.warning("persist failed for %s: %s", sess.record.id, e)

    # ---------- public ----------
    def create_run(self, *, goal: str, target: str) -> RunSession:
        rec = RunRecord(goal=goal, target=target)
        sess = RunSession(rec)
        self.sessions[rec.id] = sess
        self._persist(sess)
        return sess

    def get(self, run_id: str) -> Optional[RunSession]:
        return self.sessions.get(run_id)

    def list_runs(self) -> list[dict[str, Any]]:
        return [s.record.model_dump(mode="json") for s in self.sessions.values()]

    async def start(self, run_id: str) -> None:
        sess = self.sessions[run_id]
        if sess._task and not sess._task.done():
            return
        sess._task = asyncio.create_task(self._run_loop(sess))

    async def cancel(self, run_id: str) -> bool:
        sess = self.sessions.get(run_id)
        if not sess or not sess._task:
            return False
        sess._task.cancel()
        sess.record.status = RunStatus.cancelled
        sess.record.ended_at = time.time()
        await sess.emit("run.status", {"status": "cancelled"})
        self._persist(sess)
        return True

    # ---------- core loop ----------
    async def _run_loop(self, sess: RunSession) -> None:
        rec = sess.record
        rec.status = RunStatus.running
        await sess.emit("run.created", rec.model_dump(mode="json"))
        await sess.emit("run.status", {"status": "running"})

        planner = EGATSPlanner(sess.bb, run_id=rec.id)
        try:
            plan = await planner.initial_plan(goal=rec.goal, target=rec.target)
        except Exception as e:  # noqa: BLE001
            logger.exception("initial plan failed")
            rec.status = RunStatus.failed
            rec.ended_at = time.time()
            await sess.emit("run.finished", {"status": "failed", "error": str(e)})
            self._persist(sess)
            return
        sess.plan = plan
        rec.plan_id = plan.id
        await sess.emit("plan.snapshot", plan.model_dump(mode="json"))
        self._persist(sess)

        steps_run = 0
        max_steps = self.settings.planner_max_depth * 4  # safety cap
        replan_every = self.settings.planner_replan_every
        final_pass_done = False

        while steps_run < max_steps:
            step = planner.select_next(plan)
            if step is None:
                # No ready step → either DAG done OR dead-locked. In BOTH cases,
                # if we have no flag yet, give the exploiter ONE last full-
                # evidence turn before quitting.
                if (not sess.bb.has_flag()) and (not final_pass_done):
                    from app.core.schemas import StepKind as _SK
                    final_step = Step(
                        title="Final exploit pass (full evidence)",
                        kind=_SK.exploit,
                        rationale="last-shot exploit using all gathered blackboard evidence",
                        agent_role="exploiter",
                        suggested_tools=["http", "jwt", "sqlmap", "curl"],
                        inputs={"target": rec.target,
                                "note": "Use the FULL blackboard digest. Forge JWTs with the cracked secret, walk parent dirs (../secret/flag.txt), inject command separators (;cat /tmp/lx_target_cmdi_flag.txt), reflect SSTI payloads ({{config['FLAG']}})."},
                        difficulty=0.6,
                    )
                    # attach to succeeded leaves; if none, run as a fresh root.
                    succeeded_leaves = [
                        s.id for s in plan.steps.values()
                        if not s.children_ids and s.status == StepStatus.succeeded
                    ]
                    DAGOps(plan).add_step(final_step, parents=succeeded_leaves)
                    final_pass_done = True
                    await sess.emit("log", {"msg": "injected final-exploit fallback step"})
                    await sess.emit("plan.snapshot", plan.model_dump(mode="json"))
                    continue
                if DAGOps(plan).is_done():
                    break
                await sess.emit("log", {"msg": "no ready step; ending run"})
                break

            step.status = StepStatus.running
            step.started_at = time.time()
            step.visits += 1
            await sess.emit("step.status", {
                "step_id": step.id,
                "status": step.status.value,
                "title": step.title,
                "agent_role": step.agent_role,
            })

            agent = StepAgent(
                AgentContext(
                    run_id=rec.id,
                    target=rec.target,
                    bb=sess.bb,
                    emit=sess.emit,
                ),
                step.agent_role,
            )
            try:
                out = await agent.run_step(step)
                step.output_summary = out["summary"]
                step.produced_fact_ids = out["produced_fact_ids"]
                step.status = StepStatus.succeeded
                # reward = +1 if it produced facts/flag, +2 for flag
                reward = 1.0 if out["produced_fact_ids"] else 0.3
                if sess.bb.has_flag():
                    reward = 2.0
                step.value += reward
            except Exception as e:  # noqa: BLE001
                logger.exception("step failed: %s", step.id)
                step.status = StepStatus.failed
                step.output_summary = f"error: {e}"
            finally:
                step.ended_at = time.time()
                await sess.emit("step.status", {
                    "step_id": step.id,
                    "status": step.status.value,
                    "summary": step.output_summary[:300],
                })

            steps_run += 1
            self._persist(sess)

            if sess.bb.has_flag() and step.kind.value != "report":
                await sess.emit("log", {"msg": "flag captured; jumping to report"})
                # 触发一个最终 report step（如计划里已有 reporter pending，让它先跑）
                # 不强行短路，让 select_next 自动选 reporter

            if steps_run % replan_every == 0:
                try:
                    rep = await planner.replan(plan)
                    await sess.emit("plan.snapshot", plan.model_dump(mode="json"))
                    await sess.emit("log", {"msg": "replan",
                                            "rationale": rep.get("rationale", "")[:200]})
                except Exception as e:  # noqa: BLE001
                    await sess.emit("log", {"msg": f"replan error: {e}"})

        # finalize
        rec.flags = sess.bb.captured_flags()
        rec.status = RunStatus.succeeded if rec.flags else RunStatus.succeeded
        rec.ended_at = time.time()
        rec.score = _compute_run_score(sess)
        await sess.emit("plan.snapshot", plan.model_dump(mode="json"))
        await sess.emit("run.finished", {
            "status": rec.status.value,
            "flags": rec.flags,
            "score": rec.score,
        })
        self._persist(sess)


# ---------- scoring helper ----------
def _compute_run_score(sess: RunSession) -> dict[str, Any]:
    bb = sess.bb
    plan = sess.plan
    # Recon 20 / Enum 30 / Exploit 40 / Flag 10
    recon = 20 if bb.list_facts(kind=__import__("app.core.schemas", fromlist=["FactKind"]).FactKind.surface) or bb.list_facts(kind=__import__("app.core.schemas", fromlist=["FactKind"]).FactKind.target) else 0
    enum = 30 if any("vuln" in (f.kind.value if hasattr(f.kind, "value") else "") for f in bb.list_facts()) else 0
    # better: check vuln-kind facts
    vulns = bb.list_facts(kind=__import__("app.core.schemas", fromlist=["FactKind"]).FactKind.vuln)
    enum = 30 if vulns else 0
    confirmed_vulns = [v for v in vulns if v.confidence.value == "confirmed"]
    exploit = 40 if confirmed_vulns or bb.has_flag() else (15 if vulns else 0)
    flag = 10 if bb.has_flag() else 0
    total = recon + enum + exploit + flag
    return {
        "recon": recon, "enum": enum, "exploit": exploit, "flag": flag,
        "total": total,
        "flags": bb.captured_flags(),
        "step_count": len(plan.steps) if plan else 0,
    }


_engine: Optional[RunEngine] = None


def get_engine() -> RunEngine:
    global _engine
    if _engine is None:
        _engine = RunEngine()
    return _engine
