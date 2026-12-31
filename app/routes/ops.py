"""Health and metrics. /metrics requires a bearer token and never returns secrets."""
from fastapi import APIRouter, Depends
from app.auth import User
from app.deps import get_current_user
from app.observability import snapshot

router = APIRouter(tags=["ops"])

@router.get("/health")
def health() -> dict:
    return {"status": "ok"}

@router.get("/metrics")
def metrics(user: User = Depends(get_current_user)) -> dict:
    data = snapshot()
    data["viewer"] = user.user_id
    return data
