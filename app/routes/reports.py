"""Week 6 weekly report endpoints (F03 draft, F04 review and send).

Headers: X-Allowed-Project (project access) and X-User-Id (actor). Both are teaching
mocks; W7 replaces them with a verified identity.
"""
from __future__ import annotations
from datetime import date, datetime
from typing import Any, Callable, Literal
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing_extensions import Annotated
import psycopg
from app.routes.ask import get_answerer
from app.routes.search import PROJECTS, SearchService, get_search_service
from app.services import approval as ap
from app.services.jira_tools import JiraTools
from app.services.report_content import render_markdown
from app.services.report_service import DeliveryError, ReportService, TrainingOutboxChannel
from app.services.report_store import PgReportStore, ReportNotFound
from app.services.report_workflow import WeeklyReportWorkflow, WorkflowFailed
from app.services.report_writer import ReportWriter

router = APIRouter(prefix="/reports", tags=["weekly reports"])
Section = Literal["summary", "progress", "completed", "blockers", "risks", "next_actions", "uncertain"]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
_store: PgReportStore | None = None
_writer: ReportWriter | None = None

class CreateReportRequest(BaseModel):
    project_key: str = Field(min_length=1, max_length=20)
    sprint_id: int = Field(ge=1, le=10_000)
    as_of: date | None = Field(default=None, description="YYYY-MM-DD; default is today")

class VersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1, description="The version you reviewed")

class EditRequest(VersionRequest):
    sections: dict[Section, Annotated[list[Line], Field(max_length=100)]] = Field(min_length=1)

class RejectRequest(VersionRequest):
    reason: Line

class ReportResponse(BaseModel):
    report_id: str
    project_id: str
    sprint_id: int
    as_of: date
    status: str
    version: int
    created_by: str
    reviewer_id: str | None
    sent_at: datetime | None
    content: dict[str, Any]
    markdown: str
    run: dict[str, Any] | None = None

class AuditRow(BaseModel):
    action: str
    actor: str
    from_status: str | None
    to_status: str | None
    version: int
    detail: str | None
    at: datetime

class _LazyWriter:
    """Build the LLM client on first use, so missing .env settings fail the step, not the import."""
    def write(self, facts: list[dict[str, Any]]) -> Any:
        global _writer
        if _writer is None:
            _writer = ReportWriter()
        return _writer.write(facts)

def get_writer() -> Any:
    return _LazyWriter()

def get_report_store() -> Any:
    global _store
    if _store is None:
        try:
            _store = PgReportStore()
        except KeyError as exc:
            raise HTTPException(status_code=503, detail="settings missing; check .env") from exc
    return _store

def get_channel() -> Any:
    return TrainingOutboxChannel()

def get_jira_factory() -> Callable[[str], Any]:
    return lambda allowed: JiraTools(allowed_project=allowed)

def get_service(store: Any = Depends(get_report_store), channel: Any = Depends(get_channel)) -> ReportService:
    return ReportService(store, channel)

class Caller(BaseModel):
    project: str
    user: str

def get_caller(x_allowed_project: str | None = Header(default=None), x_user_id: str | None = Header(default=None, max_length=100)) -> Caller:
    if not x_allowed_project or not x_user_id or not x_user_id.strip():
        raise HTTPException(status_code=403, detail="access denied")
    return Caller(project=x_allowed_project, user=x_user_id.strip())

def _out(report: dict[str, Any], run: dict[str, Any] | None = None) -> ReportResponse:
    fields = {k: report[k] for k in ReportResponse.model_fields if k in report}
    return ReportResponse(**fields, markdown=render_markdown(report["content"]), run=run)

def _call(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except ReportNotFound as exc:
        raise HTTPException(status_code=404, detail="report not found") from exc
    except (ap.AccessDenied, ap.ReviewerNotAllowed) as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ap.ApprovalError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except DeliveryError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc

@router.post("/weekly", response_model=ReportResponse, status_code=201)
def create_weekly_report(
    body: CreateReportRequest,
    caller: Caller = Depends(get_caller),
    search: SearchService = Depends(get_search_service),
    answerer: Any = Depends(get_answerer),
    writer: Any = Depends(get_writer),
    jira_factory: Any = Depends(get_jira_factory),
    store: Any = Depends(get_report_store),
) -> ReportResponse:
    """Documents + sprint -> sourced draft. Never submits, approves or sends."""
    if caller.project != body.project_key:
        raise HTTPException(status_code=403, detail="access denied")
    if body.project_key not in PROJECTS:
        raise HTTPException(status_code=404, detail="project not found")
    flow = WeeklyReportWorkflow(search, answerer, writer, jira_factory, store)
    try:
        report_id, run = flow.run(body.project_key, body.sprint_id, body.as_of or date.today(), caller.project, caller.user)
    except WorkflowFailed as exc:
        raise HTTPException(status_code=exc.status_code, detail={
            "error": exc.reason, "failed_step": exc.step, "run_id": exc.run_id, "report_created": False}) from exc
    return _out(_call(lambda: store.get(report_id)), run)

@router.get("/{report_id}", response_model=ReportResponse)
def get_report(report_id: str, caller: Caller = Depends(get_caller), svc: ReportService = Depends(get_service)) -> ReportResponse:
    return _out(_call(lambda: svc.get(report_id, caller.project)))

@router.get("/{report_id}/audit", response_model=list[AuditRow])
def get_audit(report_id: str, caller: Caller = Depends(get_caller), svc: ReportService = Depends(get_service)) -> Any:
    return _call(lambda: svc.audit_log(report_id, caller.project))

@router.patch("/{report_id}", response_model=ReportResponse)
def edit_report(report_id: str, body: EditRequest, caller: Caller = Depends(get_caller), svc: ReportService = Depends(get_service)) -> ReportResponse:
    return _out(_call(lambda: svc.edit(report_id, caller.project, caller.user, body.version, body.sections)))

@router.post("/{report_id}/submit", response_model=ReportResponse)
def submit_report(report_id: str, body: VersionRequest, caller: Caller = Depends(get_caller), svc: ReportService = Depends(get_service)) -> ReportResponse:
    return _out(_call(lambda: svc.submit(report_id, caller.project, caller.user, body.version)))

@router.post("/{report_id}/approve", response_model=ReportResponse)
def approve_report(report_id: str, body: VersionRequest, caller: Caller = Depends(get_caller), svc: ReportService = Depends(get_service)) -> ReportResponse:
    return _out(_call(lambda: svc.approve(report_id, caller.project, caller.user, body.version)))

@router.post("/{report_id}/reject", response_model=ReportResponse)
def reject_report(report_id: str, body: RejectRequest, caller: Caller = Depends(get_caller), svc: ReportService = Depends(get_service)) -> ReportResponse:
    return _out(_call(lambda: svc.reject(report_id, caller.project, caller.user, body.version, body.reason)))

@router.post("/{report_id}/send", response_model=ReportResponse)
def send_report(report_id: str, caller: Caller = Depends(get_caller), svc: ReportService = Depends(get_service)) -> ReportResponse:
    """Returns 409 unless the stored report is approved."""
    return _out(_call(lambda: svc.send(report_id, caller.project, caller.user)))
