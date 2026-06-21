"""SQLite 持久化层：把 RunSession 全量快照存入 SQLite，重启后恢复。

设计：单表 runs，每行存一个 run 的 record / plan / blackboard / events JSON。
写入用 upsert，读取用 JSON 反序列化。同步 sqlite3 足够（数据量小、写频率低）。
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("lx.storage")

_lock = threading.Lock()


class RunStorage:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
        return self._conn

    def _init_db(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = self._get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                id          TEXT PRIMARY KEY,
                record      TEXT NOT NULL,
                plan        TEXT,
                blackboard  TEXT NOT NULL,
                events      TEXT,
                updated_at  REAL NOT NULL
            )
        """)
        conn.commit()

    def save_run(self, snapshot: dict[str, Any]) -> None:
        """Upsert a run session snapshot."""
        record = snapshot.get("record", {})
        run_id = record.get("id", "")
        if not run_id:
            return
        plan = snapshot.get("plan")
        blackboard = snapshot.get("blackboard", {})
        events = snapshot.get("events", [])
        with _lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO runs (id, record, plan, blackboard, events, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    record     = excluded.record,
                    plan       = excluded.plan,
                    blackboard = excluded.blackboard,
                    events     = excluded.events,
                    updated_at = excluded.updated_at
                """,
                (
                    run_id,
                    json.dumps(record, ensure_ascii=False),
                    json.dumps(plan, ensure_ascii=False) if plan else None,
                    json.dumps(blackboard, ensure_ascii=False),
                    json.dumps(events, ensure_ascii=False) if events else None,
                    time.time(),
                ),
            )
            conn.commit()

    def load_all_runs(self) -> list[dict[str, Any]]:
        """Load all runs, newest first."""
        with _lock:
            conn = self._get_conn()
            rows = conn.execute(
                "SELECT id, record, plan, blackboard, events FROM runs ORDER BY updated_at DESC"
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            try:
                results.append(
                    {
                        "record": json.loads(row["record"]),
                        "plan": json.loads(row["plan"]) if row["plan"] else None,
                        "blackboard": json.loads(row["blackboard"]),
                        "events": json.loads(row["events"]) if row["events"] else [],
                    }
                )
            except Exception as e:  # noqa: BLE001
                logger.warning("skip corrupt run %s: %s", row["id"], e)
        return results

    def delete_run(self, run_id: str) -> bool:
        with _lock:
            conn = self._get_conn()
            cur = conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
            conn.commit()
            return cur.rowcount > 0
