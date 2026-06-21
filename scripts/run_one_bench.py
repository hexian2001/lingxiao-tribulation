"""run_one_bench.py — score_one.py 的 thin subprocess wrapper。

为什么 subprocess 而不是 import：
- score_one.py 内部已用 asyncio.run + 自己的 main()，subprocess 隔离更稳
- WS 重连/超时/外网调用集中在 score_one，避免在两个 entrypoint 重复维护

用法：
    python scripts/run_one_bench.py --target sqli
    python scripts/run_one_bench.py --target sqli --timeout 200

退出码：
- 0 = score_one 退 0 (达到判定 OK)
- 非零 = score_one 失败 / 超时 / target 不存在
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCORE_ONE = ROOT / "scripts" / "score_one.py"

VALID = ["sqli", "ssti", "jwt_idor", "lfi", "cmdinject"]


def main() -> int:
    ap = argparse.ArgumentParser(
        description="end-to-end single-target real run (wraps score_one.py)")
    ap.add_argument("--target", required=True, choices=VALID)
    ap.add_argument("--timeout", type=float, default=200.0)
    args = ap.parse_args()

    if not SCORE_ONE.exists():
        print(f"[run_one_bench] missing {SCORE_ONE}", file=sys.stderr)
        return 2

    cmd = [sys.executable, str(SCORE_ONE),
           "--target", args.target, "--timeout", str(args.timeout)]
    print(f"[run_one_bench] $ {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, cwd=str(ROOT))
    print(f"[run_one_bench] score_one exited rc={proc.returncode}")
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
