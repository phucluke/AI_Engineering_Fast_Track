"""POST /auth/login and GET /auth/me. Passwords and tokens are never logged."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from app.auth import AuthError, User, issue_token, verify_password
from app.deps import get_current_user

router = APIRouter(tags=["auth"])

class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    project: str
    role: str

class MeResponse(BaseModel):
    user_id: str
    project: str
    role: str

@router.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest) -> TokenResponse:
    try:
        user = verify_password(body.username.strip(), body.password)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail="invalid credentials") from exc
    return TokenResponse(access_token=issue_token(user.user_id), user_id=user.user_id,
                         project=user.project, role=user.role)

@router.get("/auth/me", response_model=MeResponse)
def me(user: User = Depends(get_current_user)) -> MeResponse:
    return MeResponse(user_id=user.user_id, project=user.project, role=user.role)
