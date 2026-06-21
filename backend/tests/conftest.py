"""共享 pytest 桩：用 fake LLM 替换真实接口，让 planner / agent 测试可在离线下跑。"""
from __future__ import annotations

import json
from typing import Any, Callable

import pytest

from app.llm import client as llm_module


class FakeLLM:
    def __init__(self, *, replies_json: list[Any] | None = None,
                 replies_text: list[str] | None = None) -> None:
        self.replies_json = list(replies_json or [])
        self.replies_text = list(replies_text or [])
        self.calls_chat: list[list[dict[str, str]]] = []
        self.calls_chat_json: list[list[dict[str, str]]] = []

    async def chat(self, messages: list[dict[str, str]], **_: Any) -> str:
        self.calls_chat.append(messages)
        if not self.replies_text:
            return "PONG"
        return self.replies_text.pop(0)

    async def chat_json(self, messages: list[dict[str, str]], **_: Any) -> Any:
        self.calls_chat_json.append(messages)
        if not self.replies_json:
            raise RuntimeError("no canned chat_json reply queued")
        return self.replies_json.pop(0)

    async def aclose(self) -> None:
        return None


@pytest.fixture
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeLLM]:
    """Return a factory; tests call `fake_llm(replies_json=[...], replies_text=[...])`
    and the global `get_llm()` will hand back the fake."""
    def _factory(**kw: Any) -> FakeLLM:
        f = FakeLLM(**kw)
        monkeypatch.setattr(llm_module, "_default", f)
        monkeypatch.setattr(llm_module, "get_llm", lambda: f)
        # also patch downstream re-exports
        import app.llm as pkg
        monkeypatch.setattr(pkg, "get_llm", lambda: f)
        import app.planner.egats as eg
        monkeypatch.setattr(eg, "get_llm", lambda: f)
        import app.agents.agent as ag
        monkeypatch.setattr(ag, "get_llm", lambda: f)
        return f
    return _factory
