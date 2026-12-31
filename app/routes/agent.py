"""Week 5 agent endpoints: POST /agent/run and POST /analyze-sprint (F02)."""
from __future__ import annotations
from datetime import date
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from app.auth import User
from app.deps import get_current_user, require_project
from app.observability import add_tool_traces
from pydantic import BaseModel, Field
from app.services.jira_agent import JiraAgent
from app.services.jira_tools import JiraTools
from app.services.llm import (
    InvalidModelOutputError, UpstreamRateLimitError, UpstreamServerError,
    UpstreamTimeoutError, UpstreamUnavailableError,
)

router = APIRouter()
PROJECTS = frozenset({"ALPHA", "BETA", "GAMMA"})
_agent: JiraAgent | None = None

class AgentRunRequest(BaseModel):
    request: str = Field(min_length=1, max_length=4000)
    as_of: str | None = Field(default=None, description="YYYY-MM-DD for overdue classification")

class AnalyzeSprintRequest(BaseModel):
    project_key: str = Field(min_length=1, max_length=20)
    sprint_id: int = Field(ge=1, le=10_000)
    as_of: str | None = None
    summarize: bool = True

class ToolTraceOut(BaseModel):
    tool: str
    args: dict[str, Any]
    ok: bool
    status_code: int | None = None
    issue_keys: list[str] = []
    error: str | None = None

class IssueEvidenceOut(BaseModel):
    issue_key: str
    status: str
    assignee: str | None = None
    due_date: str | None = None
    blocker: str | None = None
    summary: str
    reason: str

class SprintHealthOut(BaseModel):
    project_key: str
    sprint_id: int
    as_of: str
    issue_count: int
    overdue: list[IssueEvidenceOut]
    blocked: list[IssueEvidenceOut]

class AgentResponse(BaseModel):
    status: str
    summary: str
    prompt_version: str
    traces: list[ToolTraceOut]
    health: SprintHealthOut | None = None
    tool_result: Any = None

class _LazyAgent:
    def run(self, *args, **kwargs):
        global _agent
        if _agent is None:
            _agent = JiraAgent()
        return _agent.run(*args, **kwargs)

    def analyze_sprint(self, *args, **kwargs):
        global _agent
        if _agent is None:
            _agent = JiraAgent()
        return _agent.analyze_sprint(*args, **kwargs)

def get_agent() -> Any:
    return _LazyAgent()

def _parse_as_of(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="as_of must be YYYY-MM-DD") from exc

def _map_upstream(exc: Exception) -> None:
    if isinstance(exc, UpstreamTimeoutError):
        raise HTTPException(status_code=504, detail="upstream timeout") from exc
    if isinstance(exc, UpstreamRateLimitError):
        raise HTTPException(status_code=429, detail="upstream rate limited") from exc
    if isinstance(exc, UpstreamUnavailableError):
        raise HTTPException(status_code=503, detail="upstream model overloaded") from exc
    if isinstance(exc, UpstreamServerError):
        raise HTTPException(status_code=502, detail="upstream server error") from exc
    if isinstance(exc, InvalidModelOutputError):
        raise HTTPException(status_code=502, detail="invalid model output") from exc
    if isinstance(exc, RuntimeError):
        raise HTTPException(status_code=503, detail="LLM settings missing; check .env") from exc
    raise exc

def _to_response(result) -> AgentResponse:
    health = None
    if result.health is not None:
        health = SprintHealthOut(**result.health.to_dict())
    add_tool_traces(result.traces)
    return AgentResponse(
        status=result.status,
        summary=result.summary,
        prompt_version=result.prompt_version,
        traces=[ToolTraceOut(**t.__dict__) for t in result.traces],
        health=health,
        tool_result=result.tool_result,
    )

@router.post("/agent/run", response_model=AgentResponse)
def agent_run(
    body: AgentRunRequest,
    user: User = Depends(get_current_user),
    agent: Any = Depends(get_agent),
) -> AgentResponse:
    """Free-form agent: model selects a tool; mock Jira enforces the token's project."""
    allowed = user.project
    as_of = _parse_as_of(body.as_of)
    with JiraTools(allowed_project=allowed) as tools:
        try:
            result = agent.run(body.request, tools, as_of=as_of)
        except Exception as exc:
            _map_upstream(exc)
    return _to_response(result)

@router.post("/analyze-sprint", response_model=AgentResponse)
def analyze_sprint(
    body: AnalyzeSprintRequest,
    user: User = Depends(get_current_user),
    agent: Any = Depends(get_agent),
) -> AgentResponse:
    """F02 sprint health: get_sprint_issues tool -> Python overdue/blocker -> optional summary."""
    project_key = require_project(user, body.project_key)
    as_of = _parse_as_of(body.as_of)
    with JiraTools(allowed_project=project_key) as tools:
        try:
            result = agent.analyze_sprint(
                project_key, body.sprint_id, tools, as_of=as_of, summarize=body.summarize,
            )
        except Exception as exc:
            _map_upstream(exc)
    if result.status == "denied":
        raise HTTPException(status_code=403, detail="access denied")
    if result.status == "error":
        raise HTTPException(status_code=404, detail="project or sprint not found")
    return _to_response(result)
