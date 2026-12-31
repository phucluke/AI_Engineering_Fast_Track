"""Real authentication for Week 7. Replaces the teaching headers X-Allowed-Project and X-User-Id.

Login checks a password hash and returns an HMAC-signed bearer token. The token
carries the user id and the one project that user may read. Callers cannot pick a
project by sending a header. Mock Jira still uses X-Allowed-Project internally;
the app sets that header from the verified token, never from the client.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any
import base64, hashlib, hmac, json, os, time

PROJECTS = frozenset({"ALPHA", "BETA", "GAMMA"})
TOKEN_TTL_SEC = 8 * 3600
PBKDF2_ROUNDS = 120_000
# Local/training default only. Staging must set AUTH_SECRET in the environment.
_DEFAULT_SECRET = "training-only-change-before-shared-staging"

@dataclass(frozen=True)
class User:
    user_id: str
    project: str
    role: str  # reviewer | member

# Training identities. Passwords are local fixtures, not production credentials.
# Override with AUTH_<USER>_PASSWORD (hyphens become underscores).
_USERS = {
    "pm-alpha": {"project": "ALPHA", "role": "reviewer", "password": "training-alpha"},
    "pm-beta": {"project": "BETA", "role": "reviewer", "password": "training-beta"},
    "pm-gamma": {"project": "GAMMA", "role": "reviewer", "password": "training-gamma"},
    "dev-1": {"project": "ALPHA", "role": "member", "password": "training-dev"},
}

class AuthError(Exception):
    """Safe to return: invalid credentials or token."""

def auth_secret() -> bytes:
    raw = os.environ.get("AUTH_SECRET", "").strip() or _DEFAULT_SECRET
    return raw.encode("utf-8")

def _password_for(user_id: str) -> str:
    env_key = "AUTH_" + user_id.upper().replace("-", "_") + "_PASSWORD"
    override = os.environ.get(env_key, "").strip()
    if override:
        return override
    return _USERS[user_id]["password"]

def _hash_password(user_id: str, password: str) -> bytes:
    salt = hashlib.sha256(f"w7:{user_id}".encode()).digest()
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def _ub64(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)

def list_users() -> list[User]:
    return [User(uid, row["project"], row["role"]) for uid, row in _USERS.items()]

def get_user(user_id: str) -> User | None:
    row = _USERS.get(user_id)
    if row is None:
        return None
    return User(user_id, row["project"], row["role"])

def verify_password(user_id: str, password: str) -> User:
    user = get_user(user_id)
    if user is None or not password:
        raise AuthError("invalid credentials")
    expected = _hash_password(user_id, _password_for(user_id))
    got = _hash_password(user_id, password)
    if not hmac.compare_digest(expected, got):
        raise AuthError("invalid credentials")
    return user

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
    mapping = {"ALPHA": "pm-alpha", "BETA": "pm-beta", "GAMMA": "pm-gamma"}
    try:
        return mapping[project]
    except KeyError as exc:
        raise AuthError("unknown project") from exc
