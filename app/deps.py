"""FastAPI dependencies: verified identity and server-side project access."""
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.auth import AuthError, PROJECTS, User, parse_token

_bearer = HTTPBearer(auto_error=False)

def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise HTTPException(status_code=401, detail="invalid bearer token",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        user = parse_token(creds.credentials)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail="invalid bearer token",
                            headers={"WWW-Authenticate": "Bearer"}) from exc
    request.state.user_id = user.user_id
    request.state.project = user.project
    return user

def require_project(user: User, requested: str | None) -> str:
    """Project comes from the token. The body may name a project; it must match."""
    if not requested or not str(requested).strip():
        raise HTTPException(status_code=403, detail="access denied")
    pid = str(requested).strip().upper()
    if pid != user.project:
        raise HTTPException(status_code=403, detail="access denied")
    if pid not in PROJECTS:
        raise HTTPException(status_code=404, detail="project not found")
    return pid
