"""DAGOps 单元测试 — 聚焦 Leader test_planner_dag.py 未覆盖的边界。

已被 test_planner_dag.py 覆盖：基本拓扑就绪 + skipped 视为 done。
本文件聚焦：
- add_step：未知 parent 抛 KeyError；多 root；children_ids 反向链路
- ready_steps：失败父阻塞子；skipped 父阻塞子（不被视为 ok）
- is_done：含 pending → False；含 running → False；只有终止态才 True
- stats：聚合按状态计数
"""
from __future__ import annotations

import pytest

from app.core.schemas import PlanGraph, Step, StepKind, StepStatus
from app.planner import DAGOps


def _step(title: str, kind: StepKind = StepKind.recon) -> Step:
    return Step(title=title, kind=kind, agent_role="recon")


def test_add_step_with_unknown_parent_raises_keyerror() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    with pytest.raises(KeyError, match="unknown parent"):
        ops.add_step(_step("orphan"), parents=["S-not-real"])
    # state unchanged: nothing leaked into the plan
    assert plan.steps == {}
    assert plan.root_step_ids == []


def test_multiple_roots_no_dependencies() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"))
    assert set(plan.root_step_ids) == {a.id, b.id}
    ready_titles = sorted(s.title for s in ops.ready_steps())
    assert ready_titles == ["a", "b"]


def test_children_ids_back_reference() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"), parents=[a.id])
    c = ops.add_step(_step("c"), parents=[a.id])
    # parent's children_ids contains both
    assert set(plan.steps[a.id].children_ids) == {b.id, c.id}
    # child's depends_on contains parent
    assert b.depends_on == [a.id]
    assert c.depends_on == [a.id]
    # child is not a root
    assert b.id not in plan.root_step_ids
    assert c.id not in plan.root_step_ids


def test_ready_steps_blocked_by_failed_parent() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"), parents=[a.id])
    a.status = StepStatus.failed
    # b stays pending but is NOT ready: parent is not succeeded
    ready_titles = [s.title for s in ops.ready_steps()]
    assert "b" not in ready_titles
    # is_done True because every step is in a terminal state (failed/pending? no)
    # b is still pending → is_done False
    assert ops.is_done() is False


def test_ready_steps_blocked_by_skipped_parent() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"), parents=[a.id])
    a.status = StepStatus.skipped
    # only `succeeded` parent unlocks the child; skipped should NOT count as success
    ready_titles = [s.title for s in ops.ready_steps()]
    assert "b" not in ready_titles


def test_ready_steps_excludes_running_and_succeeded() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"))
    a.status = StepStatus.running
    b.status = StepStatus.succeeded
    assert ops.ready_steps() == []


def test_is_done_false_when_pending_or_running_present() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"))
    # pending
    assert ops.is_done() is False
    a.status = StepStatus.running
    assert ops.is_done() is False
    a.status = StepStatus.succeeded
    assert ops.is_done() is False  # b still pending
    b.status = StepStatus.failed
    assert ops.is_done() is True


def test_is_done_empty_plan() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    # vacuously true
    assert ops.is_done() is True


def test_stats_counts_by_status() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"))
    c = ops.add_step(_step("c"))
    d = ops.add_step(_step("d"))
    a.status = StepStatus.succeeded
    b.status = StepStatus.succeeded
    c.status = StepStatus.failed
    # d still pending
    s = ops.stats()
    assert s.get("succeeded") == 2
    assert s.get("failed") == 1
    assert s.get("pending") == 1
    # totals match
    assert sum(s.values()) == 4


def test_diamond_topology_unlocks_after_both_parents_succeed() -> None:
    plan = PlanGraph(goal="g", target="t")
    ops = DAGOps(plan)
    a = ops.add_step(_step("a"))
    b = ops.add_step(_step("b"), parents=[a.id])
    c = ops.add_step(_step("c"), parents=[a.id])
    d = ops.add_step(_step("d"), parents=[b.id, c.id])
    a.status = StepStatus.succeeded
    # b, c ready but d still blocked
    titles = sorted(s.title for s in ops.ready_steps())
    assert titles == ["b", "c"]
    b.status = StepStatus.succeeded
    titles = sorted(s.title for s in ops.ready_steps())
    assert titles == ["c"]  # d still waiting on c
    c.status = StepStatus.succeeded
    titles = [s.title for s in ops.ready_steps()]
    assert titles == ["d"]
