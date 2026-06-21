"""FastAPI 主入口：REST + WebSocket。"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.engine import get_engine
from app.llm import get_llm
from app.tools import list_tools

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
)
logger = logging.getLogger("lx.api")

settings = get_settings()
app = FastAPI(title="Lingxiao Tribulation Backend",
              version="0.1.0",
              description="LLM-driven autonomous pentest · DAG + Blackboard + Plan&Execute")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- models ----------
class RunCreate(BaseModel):
    goal: str = Field(..., max_length=500)
    target: str = Field(..., max_length=200)
    autostart: bool = True


# ---------- endpoints ----------
@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "model": settings.llm_model, "host": settings.host, "port": settings.port}


@app.get("/api/info")
async def info() -> dict[str, Any]:
    return {
        "name": "lingxiao-tribulation",
        "version": "0.1.0",
        "model": settings.llm_model,
        "tools": list(list_tools().keys()),
        "bench_ports": settings.bench_ports,
    }


@app.get("/api/llm/ping")
async def llm_ping() -> dict[str, Any]:
    llm = get_llm()
    out = await llm.chat(
        [{"role": "user", "content": "reply with ONLY the word PONG"}],
        max_tokens=10, temperature=0.0,
    )
    return {"ok": "PONG" in out.upper(), "raw": out.strip()}


@app.get("/api/tools")
async def tools() -> dict[str, Any]:
    return list_tools()


@app.post("/api/runs")
async def create_run(req: RunCreate) -> dict[str, Any]:
    engine = get_engine()
    sess = engine.create_run(goal=req.goal, target=req.target)
    if req.autostart:
        await engine.start(sess.record.id)
    return {"run_id": sess.record.id, "status": sess.record.status.value}


@app.get("/api/runs")
async def list_runs() -> list[dict[str, Any]]:
    return get_engine().list_runs()


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str) -> dict[str, Any]:
    sess = get_engine().get(run_id)
    if not sess:
        raise HTTPException(404, f"run {run_id} not found")
    return sess.snapshot()


@app.post("/api/runs/{run_id}/cancel")
async def cancel_run(run_id: str) -> dict[str, Any]:
    ok = await get_engine().cancel(run_id)
    return {"ok": ok}


@app.websocket("/ws/runs/{run_id}")
async def ws_run(ws: WebSocket, run_id: str) -> None:
    await ws.accept()
    sess = get_engine().get(run_id)
    if not sess:
        await ws.send_json({"event": "error", "payload": {"msg": "run not found"}})
        await ws.close()
        return
    # replay
    for msg in sess.replay():
        try:
            await ws.send_json(msg)
        except Exception:  # noqa: BLE001
            return
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=2048)

    async def _push(m: dict[str, Any]) -> None:
        try:
            queue.put_nowait(m)
        except asyncio.QueueFull:
            # drop oldest to keep up
            try:
                queue.get_nowait()
            except Exception:  # noqa: BLE001
                pass

    unsub = sess.subscribe(_push)
    try:
        while True:
            m = await queue.get()
            await ws.send_json(m)
    except WebSocketDisconnect:
        pass
    except Exception as e:  # noqa: BLE001
        logger.debug("ws %s closed: %s", run_id, e)
    finally:
        unsub()


@app.on_event("startup")
async def _start() -> None:
    logger.info("lingxiao backend up: model=%s base=%s",
                settings.llm_model, settings.llm_base_url)


def main() -> None:
    import uvicorn
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    main()
