"""LLM 客户端：OpenAI 兼容接口。
- 同时提供 chat / chat_json（强制 JSON）/ stream（async generator）三种入口。
- 失败时 tenacity 重试 3 次，避免一次抖动炸掉整个 plan。"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, AsyncIterator, Optional

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import get_settings

logger = logging.getLogger("lx.llm")

_JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self) -> None:
        s = get_settings()
        self.base_url = s.llm_base_url.rstrip("/")
        self.api_key = s.llm_api_key
        self.model = s.llm_model
        self.temperature = s.llm_temperature
        self.max_tokens = s.llm_max_tokens
        self.timeout = s.llm_timeout
        self.proxy = s.http_proxy or None
        self._client = httpx.AsyncClient(timeout=self.timeout, proxy=self.proxy)

    async def aclose(self) -> None:
        await self._client.aclose()

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None,
    ) -> str:
        body = {
            "model": model or self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=8),
            retry=retry_if_exception_type((httpx.HTTPError, LLMError)),
            reraise=True,
        ):
            with attempt:
                r = await self._client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers,
                    json=body,
                )
                if r.status_code >= 400:
                    raise LLMError(f"LLM HTTP {r.status_code}: {r.text[:300]}")
                data = r.json()
                try:
                    return data["choices"][0]["message"]["content"]
                except (KeyError, IndexError) as e:
                    raise LLMError(f"unexpected payload: {data}") from e
        raise LLMError("unreachable")

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: Optional[float] = None,
    ) -> Any:
        """要求 LLM 返回严格 JSON，抗 fence 包裹。失败重试一次提示更严格。"""
        last_err: Optional[Exception] = None
        for attempt in range(2):
            text = await self.chat(messages, temperature=temperature)
            try:
                return _extract_json(text)
            except Exception as e:  # noqa: BLE001
                last_err = e
                messages = [
                    *messages,
                    {"role": "assistant", "content": text},
                    {
                        "role": "user",
                        "content": (
                            "Your previous response was not valid JSON. "
                            "Return ONLY a single valid JSON object, no prose, no fence."
                        ),
                    },
                ]
                logger.warning("chat_json retry due to: %s", e)
        raise LLMError(f"chat_json failed: {last_err}")

    async def stream(
        self,
        messages: list[dict[str, str]],
    ) -> AsyncIterator[str]:
        """SSE 流式输出（OpenAI 兼容格式）。"""
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": True,
        }
        async with self._client.stream(
            "POST",
            f"{self.base_url}/chat/completions",
            headers=self._headers,
            json=body,
        ) as r:
            if r.status_code >= 400:
                raise LLMError(f"LLM stream HTTP {r.status_code}")
            async for line in r.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    return
                try:
                    obj = json.loads(payload)
                    delta = obj["choices"][0].get("delta", {}).get("content")
                    if delta:
                        yield delta
                except Exception:  # noqa: BLE001
                    continue


def _extract_json(text: str) -> Any:
    """容忍 ```json``` fence。"""
    text = text.strip()
    m = _JSON_FENCE.search(text)
    if m:
        text = m.group(1).strip()
    # 兜底：截取第一个 { 到最后一个 }
    if not text.startswith("{") and "{" in text:
        text = text[text.index("{") : text.rindex("}") + 1]
    return json.loads(text)


_default: Optional[LLMClient] = None


def get_llm() -> LLMClient:
    global _default
    if _default is None:
        _default = LLMClient()
    return _default


async def quick_self_test() -> dict[str, Any]:
    llm = get_llm()
    out = await llm.chat(
        [
            {"role": "system", "content": "You are a sanity check."},
            {"role": "user", "content": "reply with ONLY the word PONG"},
        ],
        max_tokens=10,
        temperature=0.0,
    )
    return {"ok": "PONG" in out.upper(), "raw": out.strip()}


if __name__ == "__main__":  # pragma: no cover
    print(asyncio.run(quick_self_test()))
