"""Blackboard：所有 Agent / Planner 共享的事实空间。
设计哲学：
- 单一可信源 (single source of truth)
- 写入 immutable，更正用 supersede 不删除
- 提供订阅机制供 WebSocket 实时推送
"""
from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any, Awaitable, Callable, Optional

from app.core.schemas import Confidence, Fact, FactKind, Intent

logger = logging.getLogger("lx.blackboard")

Subscriber = Callable[[str, dict[str, Any]], Awaitable[None]]


class Blackboard:
    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self._facts: dict[str, Fact] = {}
        self._intents: dict[str, Intent] = {}
        self._superseded: dict[str, str] = {}  # old_id -> new_id
        self._tag_index: dict[str, set[str]] = defaultdict(set)
        self._kind_index: dict[FactKind, set[str]] = defaultdict(set)
        self._subscribers: list[Subscriber] = []
        self._lock = asyncio.Lock()

    # ---- subscribe ----
    def subscribe(self, fn: Subscriber) -> None:
        self._subscribers.append(fn)

    async def _emit(self, event: str, payload: dict[str, Any]) -> None:
        for s in list(self._subscribers):
            try:
                await s(event, payload)
            except Exception as e:  # noqa: BLE001
                logger.warning("subscriber error: %s", e)

    # ---- facts ----
    async def add_fact(self, fact: Fact) -> Fact:
        async with self._lock:
            self._facts[fact.id] = fact
            self._kind_index[fact.kind].add(fact.id)
            for t in fact.tags:
                self._tag_index[t].add(fact.id)
        await self._emit("fact.added", fact.model_dump(mode="json"))
        return fact

    async def supersede_fact(self, old_id: str, new_fact: Fact) -> Fact:
        async with self._lock:
            if old_id not in self._facts:
                raise KeyError(old_id)
            self._superseded[old_id] = new_fact.id
        await self.add_fact(new_fact)
        return new_fact

    def get_fact(self, fid: str) -> Optional[Fact]:
        return self._facts.get(fid)

    def list_facts(
        self,
        *,
        kind: Optional[FactKind] = None,
        tag: Optional[str] = None,
        active_only: bool = True,
    ) -> list[Fact]:
        ids: set[str]
        if kind is not None:
            ids = set(self._kind_index.get(kind, set()))
        elif tag is not None:
            ids = set(self._tag_index.get(tag, set()))
        else:
            ids = set(self._facts.keys())
        if active_only:
            ids -= set(self._superseded.keys())
        return sorted(
            (self._facts[i] for i in ids if i in self._facts),
            key=lambda f: f.created_at,
        )

    # ---- intents ----
    async def add_intent(self, intent: Intent) -> Intent:
        async with self._lock:
            self._intents[intent.id] = intent
        await self._emit("intent.added", intent.model_dump(mode="json"))
        return intent

    async def resolve_intent(self, iid: str) -> None:
        async with self._lock:
            if iid in self._intents:
                self._intents[iid].resolved = True

    def list_intents(self, *, only_open: bool = True) -> list[Intent]:
        return sorted(
            (i for i in self._intents.values() if (not only_open) or (not i.resolved)),
            key=lambda x: x.priority,
        )

    # ---- snapshot for prompt context ----
    def to_prompt_digest(self, *, max_chars: int = 4000) -> str:
        """生成给 LLM 的 evidence 摘要。优先级：flag > vuln > credential > surface > target > note"""
        priority = [
            FactKind.flag,
            FactKind.vuln,
            FactKind.credential,
            FactKind.surface,
            FactKind.target,
            FactKind.note,
            FactKind.error,
        ]
        lines: list[str] = []
        for kind in priority:
            facts = [
                f for f in self.list_facts(kind=kind)
                if f.id not in self._superseded
            ]
            if not facts:
                continue
            lines.append(f"## {kind.value} ({len(facts)})")
            for f in facts[-12:]:  # 同类只保留最近 12 条
                tag = f"[{f.confidence.value}]"
                lines.append(f"- {tag} {f.title}: {f.content[:240]}")
        intents = self.list_intents(only_open=True)
        if intents:
            lines.append("## open_intents")
            for it in intents[:8]:
                lines.append(f"- (p{it.priority}) {it.title}: {it.content[:200]}")
        text = "\n".join(lines)
        if len(text) > max_chars:
            text = text[: max_chars - 12] + "\n...[trunc]"
        return text or "(empty blackboard)"

    def snapshot(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "facts": [f.model_dump(mode="json") for f in self._facts.values()],
            "intents": [i.model_dump(mode="json") for i in self._intents.values()],
            "superseded": dict(self._superseded),
        }

    def restore(self, facts: list[dict], intents: list[dict], superseded: dict[str, str]) -> None:
        """从持久化快照恢复状态。"""
        for f in facts:
            fact = Fact(**f)
            self._facts[fact.id] = fact
            self._kind_index[fact.kind].add(fact.id)
            for t in fact.tags:
                self._tag_index[t].add(fact.id)
        for i in intents:
            intent = Intent(**i)
            self._intents[intent.id] = intent
        self._superseded = dict(superseded)

    # ---- convenience helpers ----
    async def add_simple_fact(
        self,
        kind: FactKind,
        title: str,
        content: str,
        *,
        confidence: Confidence = Confidence.likely,
        tags: Optional[list[str]] = None,
        source_step_id: Optional[str] = None,
        source_agent: Optional[str] = None,
        evidence: Optional[list[dict[str, Any]]] = None,
    ) -> Fact:
        return await self.add_fact(
            Fact(
                kind=kind,
                title=title,
                content=content,
                confidence=confidence,
                tags=tags or [],
                source_step_id=source_step_id,
                source_agent=source_agent,
                evidence=evidence or [],
            )
        )

    def has_flag(self) -> bool:
        return bool(self._kind_index.get(FactKind.flag))

    def captured_flags(self) -> list[str]:
        return [
            self._facts[i].content.strip()
            for i in self._kind_index.get(FactKind.flag, set())
            if i in self._facts and i not in self._superseded
        ]
