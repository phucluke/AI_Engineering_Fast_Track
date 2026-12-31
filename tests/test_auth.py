"""Login, bearer tokens, and the end of header-based identity. No network."""
from fastapi.testclient import TestClient
from app.auth import AuthError, issue_token, parse_token
from app.main import app
from auth_helpers import auth

client = TestClient(app)

def test_login_returns_bearer_token_for_the_users_project():
    r = client.post("/auth/login", json={"username": "pm-alpha", "password": "training-alpha"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["project"] == "ALPHA" and body["user_id"] == "pm-alpha"
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.json()["project"] == "ALPHA"

def test_wrong_password_is_401():
    r = client.post("/auth/login", json={"username": "pm-alpha", "password": "wrong"})
    assert r.status_code == 401 and r.json() == {"detail": "invalid credentials"}

def test_invalid_or_tampered_token_is_401():
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    token = issue_token("pm-alpha")
    bad = token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1]
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401

def test_expired_token_is_rejected():
    token = issue_token("pm-alpha", ttl_sec=1, now=1)
    try:
        parse_token(token, now=10)
        raise AssertionError("expired token was accepted")
    except AuthError:
        pass

def test_metrics_require_a_token_and_health_does_not():
    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 401
    r = client.get("/metrics", headers=auth("pm-alpha"))
    assert r.status_code == 200 and "estimated_cost_usd" in r.json()
