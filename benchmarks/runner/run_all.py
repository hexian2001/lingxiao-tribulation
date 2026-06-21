"""Run all 5 benchmark targets concurrently in this Python process,
each on its own port. Pure stdlib + flask, no docker."""
from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading
import time
from typing import Any

# allow `python runner/run_all.py` from benchmarks/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from targets import (  # type: ignore  # noqa: E402
    target_cmdinject,
    target_jwt_idor,
    target_lfi,
    target_sqli,
    target_ssti,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [bench] %(message)s")
log = logging.getLogger("bench")

TARGETS: list[dict[str, Any]] = [
    {"name": "sqli", "module": target_sqli, "port": 7101},
    {"name": "ssti", "module": target_ssti, "port": 7102},
    {"name": "jwt_idor", "module": target_jwt_idor, "port": 7103},
    {"name": "lfi", "module": target_lfi, "port": 7104},
    {"name": "cmdinject", "module": target_cmdinject, "port": 7105},
]


def _run(name: str, module: Any, port: int) -> None:
    log.info("starting %s on 127.0.0.1:%d", name, port)
    try:
        module.app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
    except Exception as e:  # noqa: BLE001
        log.error("%s crashed: %s", name, e)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="only this target (sqli|ssti|jwt_idor|lfi|cmdinject)")
    args = ap.parse_args()
    pool = TARGETS if not args.only else [t for t in TARGETS if t["name"] == args.only]
    if not pool:
        log.error("no target matched"); sys.exit(2)

    threads: list[threading.Thread] = []
    for t in pool:
        th = threading.Thread(
            target=_run, args=(t["name"], t["module"], t["port"]),
            daemon=True, name=f"target-{t['name']}",
        )
        th.start()
        threads.append(th)

    log.info("all up. ports: %s", {t["name"]: t["port"] for t in pool})
    log.info("press Ctrl+C to stop")
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        log.info("shutting down")


if __name__ == "__main__":
    main()
