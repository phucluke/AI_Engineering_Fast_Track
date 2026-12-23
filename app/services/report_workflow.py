"""Weekly report workflow (Week 6 / F03): documents + sprint -> sourced draft.

Fixed step order in code. Any failed step stops the run: the failure is recorded in
report_runs and no report row is created, so a partial draft cannot reach review.
"""
from __future__ import annotations
from datetime import date
from typing import Any, Callable
import logging, time, uuid
import httpx, psycopg
from fastapi import HTTPException
from app.routes.search import SearchService, retrieve
from app.services.jira_tools import JiraAccessDenied, JiraNotFound, JiraUpstreamError
from app.services.llm import (
    InvalidModelOutputError, UpstreamRateLimitError, UpstreamServerError,
    UpstreamTimeoutError, UpstreamUnavailableError,
)
from app.services.report_content import DOC_QUESTIONS, ContentBuilder, UnsourcedContent
from app.services.report_writer import PROMPT_VERSION
from app.services.sprint_health import analyze_sprint

log = logging.getLogger(__name__)
JIRA_ATTEMPTS = 2     # reads are safe to repeat; a second timeout stops the run
BUDGET_SEC = 120.0    # F03 target; checked before each step
TOP_K = 5

class WorkflowFailed(Exception):
    def __init__(self, step: str, status_code: int, reason: str, run_id: str):
        super().__init__(f"{step}: {reason}")
        self.step, self.status_code, self.reason, self.run_id = step, status_code, reason, run_id

class _StepError(Exception):
    def __init__(self, status_code: int, reason: str):
        super().__init__(reason)
        self.status_code, self.reason = status_code, reason

def _classify(exc: Exception) -> tuple[int, str]:
    """Map to an HTTP status and a fixed message. Upstream error text is never returned."""
    if isinstance(exc, _StepError):
        return exc.status_code, exc.reason
    if isinstance(exc, HTTPException):  # raised by the shared W3 retrieve()
        return exc.status_code, str(exc.detail)
    table = [
        (JiraAccessDenied, 403, "access denied"), (JiraNotFound, 404, "project not found"),
        (JiraUpstreamError, 502, "jira error"), (httpx.TimeoutException, 504, "jira timeout"),
        (httpx.HTTPError, 502, "jira unreachable"), (UpstreamTimeoutError, 504, "model timeout"),
        (UpstreamRateLimitError, 429, "model rate limited"), (UpstreamUnavailableError, 503, "model unavailable"),
        (UpstreamServerError, 502, "model server error"), (InvalidModelOutputError, 502, "invalid model output"),
        (UnsourcedContent, 502, "report has unsourced content"), (psycopg.Error, 503, "database unavailable"),
        (RuntimeError, 503, "settings missing; check .env"),
    ]
    return next(((code, msg) for cls, code, msg in table if isinstance(exc, cls)), (500, "unexpected error"))

class WeeklyReportWorkflow:
    def __init__(self, search: SearchService, answerer: Any, writer: Any, jira_factory: Callable[[str], Any], store: Any,
                 budget_sec: float = BUDGET_SEC):
        self.search, self.answerer, self.writer = search, answerer, writer
        self.jira_factory, self.store, self.budget_sec = jira_factory, store, budget_sec

    def run(self, project_key: str, sprint_id: int, as_of: date, allowed_project: str, actor: str) -> tuple[str, dict[str, Any]]:
        """Return (report_id, run). Callers must check the header against project_key first."""
        run = {"run_id": f"RUN-{uuid.uuid4().hex[:12]}", "project_id": project_key, "status": "ok",
               "failed_step": None, "prompt_version": PROMPT_VERSION, "steps": []}
        start = time.monotonic()
        b = ContentBuilder(project_key, sprint_id, as_of)
        state: dict[str, Any] = {}

        def collect_documents() -> dict[str, Any]:
            out = {}
            state["docs"] = {}
            for key, question in DOC_QUESTIONS.items():
                hits = retrieve(self.search, project_key, question, TOP_K)
                res = state["docs"][key] = self.answerer.answer(question, hits)
                out[key] = {"status": res.status, "retrieved": [h.doc_id for h in hits],
                            "cited": [c.doc_id for c in res.citations], "dropped_citations": res.dropped_citations}
            return out

        def collect_sprint() -> dict[str, Any]:
            with self.jira_factory(allowed_project) as tools:
                for attempt in range(1, JIRA_ATTEMPTS + 1):
                    try:
                        state["issues"] = tools.get_sprint_issues(project_key, sprint_id)
                        break
                    except httpx.TimeoutException:
                        log.warning("jira timeout attempt=%s", attempt)
                        if attempt == JIRA_ATTEMPTS:
                            raise
                traces = [dict(t.__dict__) for t in tools.traces]
            if not state["issues"]:
                raise _StepError(404, "sprint has no issues")
            return {"attempts": attempt, "tool_traces": traces}

        def analyze() -> dict[str, Any]:
            h = state["health"] = analyze_sprint(state["issues"], project_key, sprint_id, as_of)
            b.add_jira(state["issues"], h)
            for key, res in state["docs"].items():
                b.add_document(key, res)
            return {"overdue": [x.issue_key for x in h.overdue], "blocked": [x.issue_key for x in h.blocked],
                    "facts": len(b.facts())}

        def write_text() -> dict[str, Any]:
            draft = self.writer.write(b.facts())
            rejected = b.add_model_text("summary", draft.summary)
            rejected += b.add_model_text("next_actions", draft.next_actions)
            if not b.sections["summary"]:
                raise InvalidModelOutputError("no summary sentence is supported by the facts")
            b.fill_next_actions(state["health"])
            return {"prompt_version": PROMPT_VERSION, "rejected_sentences": rejected,
                    "kept": sum(i["origin"] == "model" for s in ("summary", "next_actions") for i in b.sections[s])}

        def save_draft() -> dict[str, Any]:
            content = b.build()  # raises if any item lacks a source from this project
            report_id = state["report_id"] = f"RPT-{uuid.uuid4().hex[:12]}"
            run["steps"].append({"step": "save_draft", "ok": True, "ms": 0, "report_id": report_id})
            self.store.create({"report_id": report_id, "project_id": project_key, "sprint_id": sprint_id,
                               "as_of": as_of, "content": content, "created_by": actor}, run)
            return {}

        for step in (collect_documents, collect_sprint, analyze, write_text, save_draft):
            t0 = time.monotonic()
            try:
                if t0 - start > self.budget_sec:
                    raise _StepError(504, "report time budget exceeded")
                detail = step()
            except Exception as exc:
                self._fail(run, step.__name__, exc, t0)
            if step is not save_draft:  # save_draft logs itself so its row is stored with the run
                run["steps"].append({"step": step.__name__, "ok": True, "ms": round(1000 * (time.monotonic() - t0)), **detail})
        return state["report_id"], run

    def _fail(self, run: dict[str, Any], step: str, exc: Exception, t0: float) -> None:
        code, reason = _classify(exc)
        run["steps"] = [s for s in run["steps"] if s["step"] != step]
        run["steps"].append({"step": step, "ok": False, "ms": round(1000 * (time.monotonic() - t0)),
                             "error": reason, "error_type": type(exc).__name__})
        run.update(status="failed", failed_step=step)
        log.warning("report run %s failed at %s: %s", run["run_id"], step, reason)
        try:
            self.store.save_failed_run(run)
        except Exception as store_exc:  # keep the original failure as the response
            log.error("could not store failed run %s: %s", run["run_id"], type(store_exc).__name__)
        raise WorkflowFailed(step, code, reason, run["run_id"]) from exc
