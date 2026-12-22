from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from sdlc.application.config import public_pipeline
from sdlc.application.run_manager import InvalidRunState, RunNotFound


def create_app(service: Any, static_dir: str | Path | None = None) -> FastAPI:
    app = FastAPI(title="SDLC//GRAPH", version="0.2.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/pipeline")
    async def get_pipeline() -> dict[str, Any]:
        return public_pipeline(service.config)

    @app.get("/api/state")
    async def get_state() -> dict[str, Any]:
        return {"run": service.current_snapshot()}

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: str) -> dict[str, Any]:
        try:
            return service.snapshot(run_id)
        except RunNotFound as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc

    @app.post("/api/runs", status_code=201)
    async def start_run() -> dict[str, Any]:
        return await service.start_run()

    @app.post("/api/runs/{run_id}/input")
    async def submit_input(run_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        try:
            snapshot = service.snapshot(run_id)
        except RunNotFound as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc
        if snapshot.get("status") != "waiting" or not snapshot.get("waiting"):
            raise HTTPException(status_code=409, detail="run is not waiting for input")
        popup = snapshot["waiting"]
        action = payload.get("action")
        actions = [
            a.get("id")
            for a in popup.get("actions", [])
            if isinstance(a, dict)
        ]
        if actions and action not in actions:
            raise HTTPException(status_code=400, detail=f"unknown action: {action!r}")
        input_cfg = popup.get("input") or {}
        if input_cfg.get("required") and not str(payload.get("text") or "").strip():
            raise HTTPException(status_code=400, detail="text is required")
        try:
            return await service.submit_input(run_id, payload)
        except InvalidRunState as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except RunNotFound as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc

    @app.post("/api/reset")
    async def reset() -> dict[str, Any]:
        await service.reset()
        return {"run": None}

    if static_dir is not None:
        path = Path(static_dir)
        if (path / "index.html").is_file():
            app.mount("/", StaticFiles(directory=str(path), html=True), name="ui")

    return app
