"""Real authentication for Week 7. Replaces the teaching headers X-Allowed-Project and X-User-Id.

Login checks a password hash and returns an HMAC-signed bearer token. The token
carries the user id and the one project that user may read. Callers cannot pick a
project by sending a header. Mock Jira still uses X-Allowed-Project internally;
the app sets that header from the verified token, never from the client.

Demo users and AUTH_SECRET come from the environment (.env). Nothing is hardcoded here.
AUTH_USERS format: user_id|project|role|password records separated by semicolons.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from dotenv import load_dotenv
import base64, hashlib, hmac, json, os, time

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

PROJECTS = frozenset({"ALPHA", "BETA", "GAMMA"})
TOKEN_TTL_SEC = 8 * 3600
PBKDF2_ROUNDS = 120_000
_ROLES = frozenset({"reviewer", "member"})

@dataclass(frozen=True)
class User:
    user_id: str
    project: str
    role: str  # reviewer | member

class AuthError(Exception):
    """Safe to return: invalid credentials or token."""

def auth_secret() -> bytes:
    raw = os.environ.get("AUTH_SECRET", "").strip()
    if not raw:
        raise RuntimeError("AUTH_SECRET is not set")
    return raw.encode("utf-8")

def _users() -> dict[str, dict[str, str]]:
    users: dict[str, dict[str, str]] = {}
    for rec in os.environ.get("AUTH_USERS", "").split(";"):
        rec = rec.strip()
        if not rec:
            continue
        parts = [p.strip() for p in rec.split("|")]
        if len(parts) != 4:
            continue
        uid, project, role, password = parts
        project = project.upper()
        if not uid or not password or project not in PROJECTS or role not in _ROLES:
            continue
        users[uid] = {"project": project, "role": role, "password": password}
    return users

def _hash_password(user_id: str, password: str) -> bytes:
    salt = hashlib.sha256(f"w7:{user_id}".encode()).digest()
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def _ub64(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)

def list_users() -> list[User]:
    return [User(uid, row["project"], row["role"]) for uid, row in _users().items()]

def get_user(user_id: str) -> User | None:
    row = _users().get(user_id)
    if row is None:
        return None
    return User(user_id, row["project"], row["role"])

def verify_password(user_id: str, password: str) -> User:
    row = _users().get(user_id)
    if row is None or not password:
        raise AuthError("invalid credentials")
    expected = _hash_password(user_id, row["password"])
    got = _hash_password(user_id, password)
    if not hmac.compare_digest(expected, got):
        raise AuthError("invalid credentials")
    return User(user_id, row["project"], row["role"])

def issue_token(user_id: str, ttl_sec: int = TOKEN_TTL_SEC, now: int | None = None) -> str:
    user = get_user(user_id)
    if user is None:
        raise AuthError("unknown user")
    issued = int(time.time() if now is None else now)
    payload = {"sub": user.user_id, "project": user.project, "role": user.role,
               "iat": issued, "exp": issued + int(ttl_sec)}
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    header = _b64(b'{"alg":"HS256","typ":"JWT"}')
    signing = f"{header}.{body}".encode()
    sig = _b64(hmac.new(auth_secret(), signing, hashlib.sha256).digest())
    return f"{header}.{body}.{sig}"

def parse_token(token: str, now: int | None = None) -> User:
    if not token or token.count(".") != 2:
        raise AuthError("invalid token")
    header, body, sig = token.split(".")
    signing = f"{header}.{body}".encode()
    expected = _b64(hmac.new(auth_secret(), signing, hashlib.sha256).digest())
    if not hmac.compare_digest(expected, sig):
        raise AuthError("invalid token")
    try:
        payload: dict[str, Any] = json.loads(_ub64(body))
    except (ValueError, json.JSONDecodeError) as exc:
        raise AuthError("invalid token") from exc
    exp = int(payload.get("exp") or 0)
    if exp < int(time.time() if now is None else now):
        raise AuthError("token expired")
    user = get_user(str(payload.get("sub") or ""))
    if user is None or user.project != payload.get("project") or user.role != payload.get("role"):
        raise AuthError("invalid token")
    if user.project not in PROJECTS:
        raise AuthError("invalid token")
    return user

def user_for_project(project: str) -> str:
    """Training helper: reviewer id for a project. Used by eval scripts."""
    pid = (project or "").strip().upper()
    for uid, row in _users().items():
        if row["project"] == pid and row["role"] == "reviewer":
            return uid
    raise AuthError("unknown project")
