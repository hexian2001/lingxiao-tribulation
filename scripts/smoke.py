"""smoke.py — backend HTTP 端点 + benchmark 靶 oracle 联合自检。

调用顺序：
1) GET  /health          → assert ok
2) GET  /api/info        → assert 包含基本字段
3) GET  /api/llm/ping    → 真实打一次 LLM (使用 backend/.env 的 LLM_BASE_URL/API_KEY)
4) GET  /api/tools       → assert 工具表非空
5) GET  /api/runs        → assert 是 list 形态
6) `python benchmarks/runner/oracle.py` → assert 5 靶全 alive (exit 0)

任一失败：打印明细到 stderr 并 sys.exit(非零)。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = os.environ.get("LX_BACKEND", "http://127.0.0.1:8077")

# 5 个 HTTP 检查 (规格里要求 "HTTP 5 个端点")
ENDPOINTS = [
    ("/health",        "ok"),
    ("/api/info",      "info"),
    ("/api/llm/ping",  "llm"),
    ("/api/tools",     "tools"),
    ("/api/runs",      "runs"),
]


def _get(path: str, timeout: float = 30.0) -> tuple[int, str]:
    req = urllib.request.Request(f"{API}{path}", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(8000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read(2000).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            pass
        return e.code, body
    except Exception as e:  # noqa: BLE001
        return 0, f"<connect_error: {e}>"


def _assert(cond: bool, msg: str, errors: list[str]) -> None:
    if not cond:
        errors.append(msg)
        print(f"[smoke] FAIL {msg}", file=sys.stderr)
    else:
        print(f"[smoke] OK   {msg}")


def main() -> int:
    print(f"[smoke] backend = {API}")
    errors: list[str] = []

    # 1-5 HTTP endpoints
    for path, kind in ENDPOINTS:
        status, body = _get(path)
        if status != 200:
            _assert(False,
                    f"{path} → status={status} body={body[:200]}",
                    errors)
            continue
        try:
            parsed = json.loads(body) if body else {}
        except Exception:  # noqa: BLE001
            parsed = {"_raw": body}

        if kind == "ok":
            _assert(parsed.get("status") in ("ok", "ready", True) or parsed.get("ok") is True,
                    f"GET {path} payload={str(parsed)[:160]}",
                    errors)
        elif kind == "info":
            _assert(isinstance(parsed, dict) and len(parsed) >= 1,
                    f"GET {path} payload={str(parsed)[:160]}",
                    errors)
        elif kind == "llm":
            ok = bool(parsed.get("ok")) or "pong" in str(parsed).lower() \
                or parsed.get("status") in ("ok", "ready")
            _assert(ok, f"GET {path} payload={str(parsed)[:200]}", errors)
        elif kind == "tools":
            # /api/tools may return either {"tools": [...]} or a top-level
            # dict mapping tool name → spec. Accept both.
            if isinstance(parsed, dict) and "tools" in parsed and parsed.get("tools") is not None:
                tools = parsed["tools"]
            else:
                tools = parsed
            ok = bool(tools) and isinstance(tools, (list, dict))
            tlen = len(tools) if hasattr(tools, "__len__") else "?"
            _assert(ok,
                    f"GET {path} returned type={type(tools).__name__} len={tlen}",
                    errors)
        elif kind == "runs":
            runs = parsed.get("runs") if isinstance(parsed, dict) else parsed
            _assert(isinstance(runs, list),
                    f"GET {path} returned type={type(runs).__name__}",
                    errors)

    # 6) oracle: must report all 5 targets alive (its own exit code is the oracle)
    print("[smoke] running benchmarks/runner/oracle.py ...")
    try:
        oracle = subprocess.run(
            [sys.executable, "benchmarks/runner/oracle.py"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception as e:  # noqa: BLE001
        oracle = None
        errors.append(f"oracle.py crashed: {e}")
        print(f"[smoke] FAIL oracle.py crashed: {e}", file=sys.stderr)
    if oracle is not None:
        print(oracle.stdout)
        if oracle.returncode != 0:
            errors.append(f"oracle exit={oracle.returncode}")
            print(f"[smoke] FAIL oracle.py exit={oracle.returncode}", file=sys.stderr)
            print(oracle.stderr, file=sys.stderr)
        else:
            try:
                snap = json.loads(oracle.stdout)
                alive = sum(1 for v in snap.values() if v.get("alive"))
                _assert(alive == 5,
                        f"oracle alive={alive}/5",
                        errors)
            except Exception as e:  # noqa: BLE001
                # exit==0 already proves all 5 alive (oracle.main exits 1 on any down)
                _assert(True, f"oracle exit=0 (parse_warn={e})", errors)

    if errors:
        print(f"\n[smoke] {len(errors)} failure(s):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        print("[smoke] FAIL", file=sys.stderr)
        return 1
    print("\n[smoke] OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
