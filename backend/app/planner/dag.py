"""DAG 工具：拓扑就绪检测、添加节点、序列化。"""
from __future__ import annotations

from typing import Iterable

from app.core.schemas import PlanGraph, Step, StepStatus


class DAGOps:
    def __init__(self, plan: PlanGraph) -> None:
        self.plan = plan

    def add_step(self, step: Step, parents: Iterable[str] = ()) -> Step:
        for p in parents:
            if p not in self.plan.steps:
                raise KeyError(f"unknown parent {p}")
            step.depends_on.append(p)
            self.plan.steps[p].children_ids.append(step.id)
        if not step.depends_on:
            self.plan.root_step_ids.append(step.id)
        self.plan.steps[step.id] = step
        return step

    def ready_steps(self) -> list[Step]:
        out: list[Step] = []
        for s in self.plan.steps.values():
            if s.status != StepStatus.pending:
                continue
            if all(
                self.plan.steps[p].status == StepStatus.succeeded
                for p in s.depends_on
            ):
                out.append(s)
        return out

    def is_done(self) -> bool:
        return all(
            s.status in (StepStatus.succeeded, StepStatus.failed, StepStatus.skipped)
            for s in self.plan.steps.values()
        )

    def stats(self) -> dict[str, int]:
        c: dict[str, int] = {}
        for s in self.plan.steps.values():
            c[s.status.value] = c.get(s.status.value, 0) + 1
        return c
