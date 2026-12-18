"""HTTP + WebSocket surface: dashboard, OBS overlay, operator controls."""
from __future__ import annotations

import asyncio
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .brain.tools import TOOL_NAMES
from .controller import Controller
from .models import Action

WEB = Path(__file__).parent / "web"


class OperatorAction(BaseModel):
    tool: str
    args: dict
    reason: str = "manual"


def create_app(ctl: Controller, run_loop: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        task = asyncio.create_task(ctl.run()) if run_loop else None
        yield
        ctl.stop()
        if task:
            await task

    app = FastAPI(title="AstraWeed", version="0.6.3", lifespan=lifespan)

    def operator(authorization: str | None = Header(default=None)) -> None:
        token = os.environ.get("ASTRA_OPERATOR_TOKEN")
        if not token or authorization != f"Bearer {token}":
            raise HTTPException(401, "operator token required")

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(WEB / "dashboard.html")

    @app.get("/overlay", include_in_schema=False)
    def overlay():
        return FileResponse(WEB / "overlay.html")

    @app.get("/api/status")
    def status():
        d = ctl.last_decision
        return {
            "tent": ctl.cfg.tent.model_dump(mode="json"),
            "brain": ctl.brain.name,
            "paused": ctl.paused,
            "telemetry": ctl.latest.to_dict() if ctl.latest else None,
            "targets": ctl.cfg.targets().model_dump(),
            "alarms": ctl.alarms,
            "last_decision": {"ts": d.ts, "model": d.model, "summary": d.summary} if d else None,
        }

    @app.get("/api/usage")
    def usage():
        """GPT-6.3 Astra token use and spend, measured from API responses, plus the budget estimate."""
        from .brain.cost import estimate

        now = time.time()
        return {"model": ctl.cfg.astra.model, "last_24h": ctl.journal.usage_since(now - 86_400),
                "last_30d": ctl.journal.usage_since(now - 30 * 86_400), "estimate": estimate(ctl.cfg.astra)}

    @app.post("/api/review", dependencies=[Depends(operator)])
    async def review_now():
        rv = await ctl.daily_review(force=True)
        return {"review": rv.text if rv else None}

    @app.get("/api/telemetry")
    def telemetry(n: int = 720):
        return ctl.journal.recent_telemetry(min(n, 10_000))

    @app.get("/api/decisions")
    def decisions(n: int = 20):
        return ctl.journal.recent_decisions(n)

    @app.get("/api/actions")
    def actions(n: int = 50):
        return ctl.journal.recent_actions(n)

    @app.post("/api/think", dependencies=[Depends(operator)])
    async def think_now():
        d = await ctl.think(force=True)
        return {"summary": d.summary if d else None}

    @app.post("/api/pause", dependencies=[Depends(operator)])
    def pause():
        ctl.paused = True
        return {"paused": True}

    @app.post("/api/resume", dependencies=[Depends(operator)])
    def resume():
        ctl.paused = False
        return {"paused": False}

    @app.post("/api/action", dependencies=[Depends(operator)])
    async def manual(a: OperatorAction):
        if a.tool not in TOOL_NAMES:
            raise HTTPException(400, f"unknown tool {a.tool}")
        v = await ctl.apply(Action(a.tool, a.args, "operator", a.reason))
        return {"allowed": v.allowed, "applied": v.final_args, "notes": v.notes}

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        q = ctl.subscribe()
        try:
            if ctl.latest:
                await sock.send_json({"type": "telemetry", "data": ctl.latest.to_dict(), "alarms": ctl.alarms})
            while True:
                await sock.send_json(await q.get())
        except WebSocketDisconnect:
            pass
        finally:
            ctl.unsubscribe(q)

    return app
