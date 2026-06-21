"""Typed Tool Layer：每个工具都暴露 `name / schema / run` 三件套，
返回结构化结果而不是裸 stdout，让 LLM 不用再二次解析。
PentestGPT V2 论文里 Tool Layer 的核心思想就是 typed + parsed evidence。
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import shlex
import shutil
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

import httpx

from app.core.config import get_settings

logger = logging.getLogger("lx.tools")

_PROXY = get_settings().http_proxy or None


@dataclass
class ToolResult:
    ok: bool
    summary: str
    parsed: dict[str, Any]
    stdout: str = ""
    stderr: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "summary": self.summary,
            "parsed": self.parsed,
            "stdout": self.stdout[-4000:],
            "stderr": self.stderr[-1000:],
        }


class BaseTool:
    name: str = "base"
    description: str = ""
    schema: dict[str, Any] = {}

    async def run(self, **kwargs: Any) -> ToolResult:
        raise NotImplementedError


# ---------- shared shell helper ----------
async def _run_cmd(cmd: list[str], *, timeout: float = 60.0) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, "", f"timeout after {timeout}s"
    return proc.returncode or 0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def _which(bin_: str) -> bool:
    return shutil.which(bin_) is not None


# ---------- HTTP ----------
class HttpTool(BaseTool):
    name = "http"
    description = "HTTP request with full control: method, headers, body, cookies, params."
    schema = {
        "method": "GET|POST|PUT|DELETE",
        "url": "str",
        "headers": "dict (optional)",
        "params": "dict (optional)",
        "data": "str|dict (optional, form/body)",
        "json_body": "dict (optional)",
        "cookies": "dict (optional)",
        "follow_redirects": "bool default true",
        "timeout": "float default 15",
    }

    async def run(self, **kw: Any) -> ToolResult:
        method = (kw.get("method") or "GET").upper()
        url = kw["url"]
        try:
            async with httpx.AsyncClient(
                follow_redirects=kw.get("follow_redirects", True),
                timeout=kw.get("timeout", 15),
                proxy=_PROXY,
            ) as c:
                r = await c.request(
                    method, url,
                    headers=kw.get("headers") or {},
                    params=kw.get("params") or None,
                    data=kw.get("data") or None,
                    json=kw.get("json_body") or None,
                    cookies=kw.get("cookies") or None,
                )
            body = r.text[:8000]
            parsed = {
                "status": r.status_code,
                "url": str(r.url),
                "headers": dict(r.headers),
                "body_len": len(r.text),
                "body_preview": body[:1500],
            }
            flag = _scan_flags(r.text)
            if flag:
                parsed["flags_found"] = flag
            return ToolResult(
                ok=True,
                summary=f"{method} {url} -> {r.status_code} ({len(r.text)} bytes)"
                + (f" FLAG={flag[0]}" if flag else ""),
                parsed=parsed,
                stdout=body,
            )
        except Exception as e:  # noqa: BLE001
            return ToolResult(ok=False, summary=f"http error: {e}",
                              parsed={"error": str(e)}, stderr=str(e))


# ---------- nmap ----------
class NmapTool(BaseTool):
    name = "nmap"
    description = "Service & port scan."
    schema = {"target": "str (host or host:port)", "ports": "str default 'top100'", "fast": "bool default true"}

    async def run(self, **kw: Any) -> ToolResult:
        if not _which("nmap"):
            return ToolResult(False, "nmap not installed", {"error": "binary missing"})
        target = kw["target"]
        host, port = _split_hostport(target)
        ports_arg = kw.get("ports") or "top100"
        cmd = ["nmap", "-Pn", "-sT"]
        if kw.get("fast", True):
            cmd += ["-T4"]
        if ports_arg == "top100":
            cmd += ["--top-ports", "100"]
        elif ports_arg == "all":
            cmd += ["-p-"]
        else:
            cmd += ["-p", ports_arg]
        if port:
            cmd += ["-p", str(port)]
        cmd += [host]
        rc, out, err = await _run_cmd(cmd, timeout=120)
        open_ports = re.findall(r"^(\d+)/tcp\s+open\s+(\S+)", out, re.M)
        return ToolResult(
            ok=rc == 0,
            summary=f"nmap {host}: {len(open_ports)} open ports",
            parsed={"open_ports": [{"port": int(p), "service": s} for p, s in open_ports]},
            stdout=out, stderr=err,
        )


# ---------- sqlmap ----------
class SqlmapTool(BaseTool):
    name = "sqlmap"
    description = "Automated SQL injection probing on a URL/param."
    schema = {
        "url": "str (with injection point)",
        "data": "str (POST body, optional)",
        "level": "1-5",
        "risk": "1-3",
        "extra_args": "list[str] optional",
    }

    async def run(self, **kw: Any) -> ToolResult:
        if not _which("sqlmap"):
            return ToolResult(False, "sqlmap not installed", {"error": "binary missing"})
        url = kw["url"]
        cmd = ["sqlmap", "-u", url, "--batch", "--random-agent",
               "--level", str(kw.get("level", 2)),
               "--risk", str(kw.get("risk", 2)),
               "--threads", "4",
               "--smart", "--flush-session",
               "--time-sec=2"]
        if kw.get("data"):
            cmd += ["--data", kw["data"]]
        if kw.get("dump_table"):
            cmd += ["-T", kw["dump_table"], "--dump"]
        if kw.get("dbs"):
            cmd += ["--dbs"]
        if kw.get("extra_args"):
            cmd += list(kw["extra_args"])
        rc, out, err = await _run_cmd(cmd, timeout=180)
        injectable = "is vulnerable" in out or "Parameter:" in out
        techniques = re.findall(r"Type:\s+([^\n]+)", out)
        flag = _scan_flags(out)
        return ToolResult(
            ok=injectable,
            summary=("sqlmap: injectable" if injectable else "sqlmap: not vulnerable")
                    + (f" FLAG={flag[0]}" if flag else ""),
            parsed={
                "injectable": injectable,
                "techniques": techniques,
                "flags_found": flag,
            },
            stdout=out, stderr=err,
        )


# ---------- gobuster (dirbuster-ish) ----------
class GobusterTool(BaseTool):
    name = "gobuster"
    description = "Directory/file brute force."
    schema = {"url": "str", "wordlist": "str optional", "extensions": "str optional"}

    async def run(self, **kw: Any) -> ToolResult:
        if not _which("gobuster"):
            return ToolResult(False, "gobuster not installed", {"error": "binary missing"})
        url = kw["url"]
        wl = kw.get("wordlist") or _builtin_wordlist()
        cmd = ["gobuster", "dir", "-q", "-u", url, "-w", wl, "-t", "40",
               "--no-error", "--timeout", "5s"]
        if kw.get("extensions"):
            cmd += ["-x", kw["extensions"]]
        rc, out, err = await _run_cmd(cmd, timeout=90)
        found = re.findall(r"^(/\S+)\s+\(Status:\s+(\d+)\)", out, re.M)
        return ToolResult(
            ok=True,
            summary=f"gobuster: {len(found)} paths",
            parsed={"paths": [{"path": p, "status": int(s)} for p, s in found]},
            stdout=out, stderr=err,
        )


# ---------- curl (gp simple) ----------
class CurlTool(BaseTool):
    name = "curl"
    description = "Fallback raw curl command (use HttpTool when possible)."
    schema = {"args": "list[str]"}

    async def run(self, **kw: Any) -> ToolResult:
        if not _which("curl"):
            return ToolResult(False, "curl not installed", {})
        cmd = ["curl", "-sS", "-i", "--max-time", "20"] + list(kw.get("args") or [])
        rc, out, err = await _run_cmd(cmd, timeout=30)
        flag = _scan_flags(out)
        return ToolResult(rc == 0, f"curl rc={rc}" + (f" FLAG={flag[0]}" if flag else ""),
                          {"rc": rc, "flags_found": flag}, out, err)


# ---------- jwt (decode + bruteforce HS256) ----------
class JWTTool(BaseTool):
    name = "jwt"
    description = "Decode JWT and try a tiny secret list (HS256)."
    schema = {"token": "str", "secrets": "list[str] optional"}

    async def run(self, **kw: Any) -> ToolResult:
        try:
            import jwt as pyjwt  # type: ignore
            from jwt import InvalidSignatureError, PyJWS  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ToolResult(False, "PyJWT missing", {"error": str(e)})
        token = kw["token"].strip()
        secrets = list(kw.get("secrets") or _COMMON_SECRETS)
        try:
            header = pyjwt.get_unverified_header(token)
            payload = pyjwt.decode(token, options={"verify_signature": False})
        except Exception as e:  # noqa: BLE001
            return ToolResult(False, f"decode failed: {e}", {"error": str(e)})
        # Use bare PyJWS so we ONLY verify signature; modern PyJWT enforces
        # claim shape (e.g. sub must be string) which can mask a successful
        # crack with InvalidSubjectError on a perfectly valid key.
        jws = PyJWS(options={"verify_signature": True})
        alg = header.get("alg", "HS256")
        cracked: Optional[str] = None
        for s in secrets:
            try:
                jws.decode(token, key=s, algorithms=[alg])
                cracked = s
                break
            except InvalidSignatureError:
                continue
            except Exception:  # noqa: BLE001
                # malformed token / unsupported alg — abort the loop.
                break
        return ToolResult(
            ok=True,
            summary=f"jwt decoded; cracked={cracked!r}",
            parsed={"header": header, "payload": payload, "secret": cracked},
        )


# ---------- jwt_forge (sign a custom payload with a known secret) ----------
class JWTForgeTool(BaseTool):
    name = "jwt_forge"
    description = (
        "Forge an HS256 JWT given a known secret and an arbitrary payload dict. "
        "Use this AFTER `jwt` has cracked the secret to mint admin tokens for IDOR."
    )
    schema = {
        "secret": "str (HS256 key, e.g. 'secret')",
        "payload": "dict (e.g. {'sub': 1, 'is_admin': true})",
        "alg": "str default HS256",
    }

    async def run(self, **kw: Any) -> ToolResult:
        try:
            import jwt as pyjwt  # type: ignore
        except Exception as e:  # noqa: BLE001
            return ToolResult(False, "PyJWT missing", {"error": str(e)})
        secret = kw.get("secret")
        payload = kw.get("payload") or {}
        alg = kw.get("alg") or "HS256"
        if not isinstance(secret, str) or not isinstance(payload, dict):
            return ToolResult(False, "need secret:str and payload:dict", {})
        try:
            tok = pyjwt.encode(payload, secret, algorithm=alg)
            if isinstance(tok, bytes):
                tok = tok.decode("ascii")
        except Exception as e:  # noqa: BLE001
            return ToolResult(False, f"encode failed: {e}", {"error": str(e)})
        return ToolResult(
            ok=True,
            summary=f"forged {alg} token for payload keys={list(payload)}",
            parsed={"token": tok, "alg": alg, "payload": payload},
        )


# ---------- shell (sandboxed) ----------
class ShellTool(BaseTool):
    name = "shell"
    description = "Run an allow-listed shell command (no pipes/no shell metachars)."
    schema = {"argv": "list[str]"}

    ALLOW = {"echo", "cat", "ls", "head", "tail", "wc", "grep", "ping",
             "host", "dig", "whatweb"}

    async def run(self, **kw: Any) -> ToolResult:
        argv = list(kw.get("argv") or [])
        if not argv:
            return ToolResult(False, "empty argv", {})
        if argv[0] not in self.ALLOW:
            return ToolResult(False, f"binary not allow-listed: {argv[0]}",
                              {"allow": sorted(self.ALLOW)})
        rc, out, err = await _run_cmd(argv, timeout=20)
        return ToolResult(rc == 0, f"{argv[0]} rc={rc}",
                          {"rc": rc}, out, err)


# ---------- registry ----------
TOOLS: dict[str, BaseTool] = {
    t.name: t for t in [
        HttpTool(), NmapTool(), SqlmapTool(), GobusterTool(),
        CurlTool(), JWTTool(), JWTForgeTool(), ShellTool(),
    ]
}


def list_tools() -> dict[str, dict[str, Any]]:
    return {n: {"description": t.description, "schema": t.schema} for n, t in TOOLS.items()}


async def call_tool(name: str, **kw: Any) -> ToolResult:
    if name not in TOOLS:
        return ToolResult(False, f"unknown tool {name}", {"error": "unknown_tool"})
    try:
        return await TOOLS[name].run(**kw)
    except Exception as e:  # noqa: BLE001
        logger.exception("tool %s crashed", name)
        return ToolResult(False, f"{name} crashed: {e}", {"error": str(e)})


# ---------- helpers ----------
_FLAG_RE = re.compile(r"flag\{[^}\s]{2,80}\}", re.I)


def _scan_flags(text: str) -> list[str]:
    return list({m.group(0) for m in _FLAG_RE.finditer(text or "")})


def _split_hostport(target: str) -> tuple[str, Optional[int]]:
    if "://" in target:
        u = urlparse(target)
        return u.hostname or target, u.port
    if ":" in target:
        h, p = target.rsplit(":", 1)
        try:
            return h, int(p)
        except ValueError:
            return target, None
    return target, None


_COMMON_SECRETS = [
    "secret", "supersecret", "changeme", "jwtsecret", "lingxiao",
    "tribulation", "qiankun", "flag", "admin", "password", "123456",
    "very_secret_jwt_key", "topsecret", "key", "test",
]


def _builtin_wordlist() -> str:
    """生成 / 复用一个轻量字典，免依赖 SecLists。"""
    import os
    import tempfile
    p = os.path.join(tempfile.gettempdir(), "lx_wordlist.txt")
    if os.path.exists(p):
        return p
    words = [
        "admin", "login", "api", "robots.txt", "config", ".git/HEAD",
        "backup", "test", "dev", "old", "private", "secret", "secrets",
        "uploads", "files", "static", "user", "users", "register",
        "logout", "dashboard", "internal", "v1", "v2", "graphql",
        "search", "products", "products/1", "notes", "notes/1",
        "ping", "exec", "render", "templates", "download",
        "flag", "flag.txt", ".env", "swagger", "docs",
    ]
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(words))
    return p
