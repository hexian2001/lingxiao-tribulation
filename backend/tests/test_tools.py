"""tools.registry 单元测试：仅测纯函数与不依赖网络的分支。"""
from __future__ import annotations

import asyncio

from app.tools import call_tool, list_tools


def test_list_tools_contract() -> None:
    reg = list_tools()
    for must in ("http", "nmap", "sqlmap", "gobuster", "curl", "jwt", "shell"):
        assert must in reg
        assert "description" in reg[must]
        assert "schema" in reg[must]


def test_unknown_tool_returns_error() -> None:
    async def go() -> None:
        r = await call_tool("nope", a=1)
        assert r.ok is False
        assert "unknown_tool" in r.parsed.get("error", "") or "unknown" in r.summary
    asyncio.run(go())


def test_shell_allowlist() -> None:
    async def go() -> None:
        r = await call_tool("shell", argv=["rm", "-rf", "/"])
        assert r.ok is False
        assert "allow-listed" in r.summary
        # echo IS allow-listed
        r2 = await call_tool("shell", argv=["echo", "hi"])
        assert r2.ok and "hi" in r2.stdout
    asyncio.run(go())


def test_jwt_decode_and_crack() -> None:
    import jwt as pyjwt
    tok = pyjwt.encode({"sub": 1, "is_admin": True}, "secret", algorithm="HS256")

    async def go() -> None:
        r = await call_tool("jwt", token=tok)
        assert r.ok
        assert r.parsed["secret"] == "secret"
        assert r.parsed["payload"]["is_admin"] is True
    asyncio.run(go())
