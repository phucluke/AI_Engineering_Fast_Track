"""Latency and metrics records do not include secrets. No network."""
from fastapi.testclient import TestClient
from app.main import app
from app.observability import reset, snapshot
from auth_helpers import auth

def test_metrics_record_latency_and_omit_authorization():
    reset()
    c = TestClient(app)
    r = c.post("/auth/login", json={"username": "pm-alpha", "password": "training-alpha"})
    token = r.json()["access_token"]
    c.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    data = c.get("/metrics", headers=auth("pm-alpha")).json()
    assert data["requests"] >= 2
    blob = str(data)
    assert token not in blob and "training-alpha" not in blob
    assert any(row["path"] == "/auth/me" and row["latency_ms"] >= 0 for row in data["recent"])
    assert snapshot()["requests"] >= 2
