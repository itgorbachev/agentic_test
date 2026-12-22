from pathlib import Path

import httpx
import pytest

from sdlc.application.config import load_pipeline_config
from sdlc.presentation.api import create_app

ROOT = Path(__file__).resolve().parents[2]


class StubService:
    def __init__(self):
        self.config = load_pipeline_config(ROOT / "config" / "pipeline.yaml")
        self.current = None
        self.submitted = []
        self.reset_called = False

    async def start_run(self):
        self.current = {
            "id": "run-1",
            "status": "waiting",
            "cycle": 1,
            "iteration": 0,
            "elapsedMs": 0,
            "waitElapsedMs": 0,
            "waiting": {
                "nodeId": "intake",
                "type": "intent",
                "title": "Опишите intent",
                "input": {"required": True, "label": "INTENT"},
                "actions": [{"id": "submit", "label": "ПЕРЕДАТЬ"}],
            },
            "nodes": {},
            "edges": {},
            "events": [],
            "error": None,
        }
        return self.current

    async def submit_input(self, run_id, value):
        self.submitted.append((run_id, value))
        self.current = {**self.current, "status": "running", "waiting": None}
        return self.current

    def snapshot(self, run_id):
        from sdlc.application.run_manager import RunNotFound

        if run_id != "run-1" or self.current is None:
            raise RunNotFound(run_id)
        return self.current

    def current_snapshot(self):
        return self.current

    async def reset(self):
        self.reset_called = True
        self.current = None


@pytest.fixture
def app_and_service(tmp_path):
    service = StubService()
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("<html><body>SDLC</body></html>", encoding="utf-8")
    app = create_app(service, static_dir=static)
    return app, service


async def test_pipeline_and_state_endpoints(app_and_service):
    app, service = app_and_service
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/pipeline")
        assert r.status_code == 200
        data = r.json()
        assert data["meta"]["name"] == "SDLC//GRAPH"
        assert any(n["id"] == "gate-release" for n in data["nodes"])
        assert any(e["from"] == "build" and e["to"] == "review" for e in data["edges"])

        r = await client.get("/api/state")
        assert r.json() == {"run": None}

        r = await client.post("/api/runs")
        assert r.status_code == 201
        assert r.json()["waiting"]["type"] == "intent"

        r = await client.get("/api/state")
        assert r.json()["run"]["id"] == "run-1"


async def test_input_validation_and_submission(app_and_service):
    app, service = app_and_service
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # unknown run
        r = await client.post("/api/runs/nope/input", json={"action": "submit", "text": "x"})
        assert r.status_code == 404

        await client.post("/api/runs")

        # unknown action
        r = await client.post("/api/runs/run-1/input", json={"action": "bad", "text": "x"})
        assert r.status_code == 400

        # required text missing
        r = await client.post("/api/runs/run-1/input", json={"action": "submit", "text": "  "})
        assert r.status_code == 400
        assert service.submitted == []

        r = await client.post("/api/runs/run-1/input", json={"action": "submit", "text": "Add feature"})
        assert r.status_code == 200
        assert r.json()["status"] == "running"
        assert service.submitted == [("run-1", {"action": "submit", "text": "Add feature"})]

        # no longer waiting
        r = await client.post("/api/runs/run-1/input", json={"action": "submit", "text": "again"})
        assert r.status_code == 409


async def test_reset_and_static_serving(app_and_service):
    app, service = app_and_service
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/runs")
        r = await client.post("/api/reset")
        assert r.status_code == 200
        assert r.json() == {"run": None}
        assert service.reset_called is True
        r = await client.get("/")
        assert r.status_code == 200
        assert "SDLC" in r.text
