"""DAG ops + EGATS planner 单元测试（用 FakeLLM）。"""
from __future__ import annotations

import asyncio

import pytest

from app.blackboard import Blackboard
from app.core.schemas import (
    Confidence,
    Fact,
    FactKind,
    PlanGraph,
    Step,
    StepKind,
    StepStatus,
)
from app.planner import DAGOps, EGATSPlanner


def _step(title: str, kind: StepKind = StepKind.recon) -> Step:
    return Step(title=title, kind=kind, agent_role="recon")


def test_dag_add_and_ready() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"), parents=[a.id])
    c = ops.add_step(_step("c"), parents=[a.id, b.id])
    ready = [s.title for s in ops.ready_steps()]
    assert ready == ["a"]
    a.status = StepStatus.succeeded
    ready = [s.title for s in ops.ready_steps()]
    assert ready == ["b"]
    b.status = StepStatus.succeeded
    ready = [s.title for s in ops.ready_steps()]
    assert ready == ["c"]


def test_dag_is_done() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"), parents=[a.id])
    assert not ops.is_done()
    a.status = StepStatus.succeeded
    b.status = StepStatus.skipped
    assert ops.is_done()


def test_blackboard_supersede_and_digest() -> None:
    bb = Blackboard("R-x")

    async def go() -> None:
        f1 = await bb.add_simple_fact(FactKind.target, "host", "127.0.0.1")
        await bb.add_simple_fact(FactKind.surface, "open port", "7101/tcp http")
        await bb.add_simple_fact(FactKind.flag, "got it", "flag{abc}",
                                 confidence=Confidence.confirmed)
        new = Fact(kind=FactKind.target, title="host (refined)",
                   content="127.0.0.1 (real)")
        await bb.supersede_fact(f1.id, new)
        active = bb.list_facts(active_only=True)
        titles = [f.title for f in active]
        assert "host" not in titles  # superseded
        assert "host (refined)" in titles
        digest = bb.to_prompt_digest()
        assert "flag{abc}" in digest
        assert bb.has_flag()
        assert bb.captured_flags() == ["flag{abc}"]
    asyncio.run(go())


@pytest.mark.asyncio
async def test_egats_initial_plan_with_fake_llm(fake_llm) -> None:
    fake = fake_llm(replies_json=[
        {
            "rationale": "test",
            "steps": [
                {"title": "Recon: HTTP", "kind": "recon",
                 "agent_role": "recon", "suggested_tools": ["http"],
                 "depends_on_titles": [], "difficulty": 0.2},
                {"title": "Probe SQLi", "kind": "exploit",
                 "agent_role": "exploiter", "suggested_tools": ["sqlmap"],
                 "depends_on_titles": ["Recon: HTTP"], "difficulty": 0.6},
            ],
        }
    ])
    bb = Blackboard("R-test")
    planner = EGATSPlanner(bb, run_id="R-test")
    plan = await planner.initial_plan(goal="capture flag", target="http://127.0.0.1:7101/")
    assert len(plan.steps) == 2
    titles = [s.title for s in plan.steps.values()]
    assert "Recon: HTTP" in titles
    # parent linkage
    sqli = next(s for s in plan.steps.values() if s.title == "Probe SQLi")
    recon = next(s for s in plan.steps.values() if s.title == "Recon: HTTP")
    assert sqli.depends_on == [recon.id]
    # selection respects topology
    nxt = planner.select_next(plan)
    assert nxt is not None and nxt.title == "Recon: HTTP"


@pytest.mark.asyncio
async def test_egats_replan_adds_step(fake_llm) -> None:
    fake = fake_llm(replies_json=[
        {  # initial
            "rationale": "init",
            "steps": [
                {"title": "Recon", "kind": "recon", "agent_role": "recon",
                 "suggested_tools": ["http"], "depends_on_titles": [],
                 "difficulty": 0.1},
            ],
        },
        {  # replan
            "rationale": "saw new endpoint",
            "add_steps": [
                {"title": "Exploit /admin", "kind": "exploit",
                 "agent_role": "exploiter", "suggested_tools": ["http"],
                 "depends_on_titles": ["Recon"], "difficulty": 0.5},
            ],
            "skip_step_ids": [],
            "boost_step_ids": [],
        },
    ])
    bb = Blackboard("R-test")
    planner = EGATSPlanner(bb, run_id="R-test")
    plan = await planner.initial_plan(goal="g", target="http://127.0.0.1/")
    n0 = len(plan.steps)
    await bb.add_simple_fact(FactKind.surface, "found /admin", "GET /admin -> 401")
    rep = await planner.replan(plan)
    assert len(plan.steps) == n0 + 1
    assert any(s.title == "Exploit /admin" for s in plan.steps.values())
    assert "saw new endpoint" in rep.get("rationale", "")
