"""共享数据契约。前后端通过这套 schema 通信，禁止任意 dict 满天飞。"""
from __future__ import annotations

import time
import uuid
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


def _uid(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def _now() -> float:
    return time.time()


# ============== Blackboard 节点 ==============
class FactKind(str, Enum):
    target = "target"
    surface = "surface"            # 端口/URL/参数表面
    vuln = "vuln"
    credential = "credential"
    flag = "flag"
    note = "note"
    error = "error"


class Confidence(str, Enum):
    confirmed = "confirmed"
    likely = "likely"
    tentative = "tentative"


class Fact(BaseModel):
    id: str = Field(default_factory=lambda: _uid("F"))
    kind: FactKind
    title: str
    content: str
    confidence: Confidence = Confidence.likely
    tags: list[str] = Field(default_factory=list)
    source_step_id: Optional[str] = None
    source_agent: Optional[str] = None
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    created_at: float = Field(default_factory=_now)


class Intent(BaseModel):
    """探索意图，可被 planner 转成新 step。"""
    id: str = Field(default_factory=lambda: _uid("I"))
    title: str
    content: str
    priority: int = 5  # 1-10, 1 最高
    tags: list[str] = Field(default_factory=list)
    resolved: bool = False
    created_at: float = Field(default_factory=_now)


# ============== DAG / Plan ==============
class StepStatus(str, Enum):
    pending = "pending"
    ready = "ready"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    skipped = "skipped"


class StepKind(str, Enum):
    recon = "recon"
    enumerate = "enumerate"
    exploit = "exploit"
    post = "post"
    report = "report"


class Step(BaseModel):
    id: str = Field(default_factory=lambda: _uid("S"))
    title: str
    kind: StepKind
    rationale: str = ""
    agent_role: str = "exploiter"  # recon / enumerator / exploiter / reporter
    suggested_tools: list[str] = Field(default_factory=list)
    inputs: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    status: StepStatus = StepStatus.pending
    # EGATS 字段
    visits: int = 0
    value: float = 0.0           # 累计 reward
    difficulty: float = 0.5      # TDI: 0=易 1=难
    parent_id: Optional[str] = None
    children_ids: list[str] = Field(default_factory=list)
    # 运行态
    started_at: Optional[float] = None
    ended_at: Optional[float] = None
    output_summary: str = ""
    produced_fact_ids: list[str] = Field(default_factory=list)


class PlanGraph(BaseModel):
    """攻击树/DAG。允许 step 有多个 parent → 实质是 DAG。"""
    id: str = Field(default_factory=lambda: _uid("P"))
    goal: str
    target: str
    steps: dict[str, Step] = Field(default_factory=dict)
    root_step_ids: list[str] = Field(default_factory=list)
    created_at: float = Field(default_factory=_now)
    updated_at: float = Field(default_factory=_now)


# ============== Run / 审计 ==============
class RunStatus(str, Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    cancelled = "cancelled"


class ToolCall(BaseModel):
    id: str = Field(default_factory=lambda: _uid("T"))
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    started_at: float = Field(default_factory=_now)
    ended_at: Optional[float] = None
    ok: bool = False
    stdout: str = ""
    stderr: str = ""
    parsed: dict[str, Any] = Field(default_factory=dict)


class RunRecord(BaseModel):
    id: str = Field(default_factory=lambda: _uid("R"))
    goal: str
    target: str
    status: RunStatus = RunStatus.queued
    plan_id: Optional[str] = None
    flags: list[str] = Field(default_factory=list)
    score: Optional[dict[str, Any]] = None
    started_at: float = Field(default_factory=_now)
    ended_at: Optional[float] = None
    notes: list[str] = Field(default_factory=list)


# ============== WebSocket events ==============
WSEventName = Literal[
    "run.created",
    "run.status",
    "plan.snapshot",
    "step.status",
    "fact.added",
    "intent.added",
    "tool.call",
    "tool.result",
    "log",
    "agent.thought",
    "run.finished",
]


class WSEvent(BaseModel):
    event: WSEventName
    run_id: str
    ts: float = Field(default_factory=_now)
    payload: dict[str, Any] = Field(default_factory=dict)
