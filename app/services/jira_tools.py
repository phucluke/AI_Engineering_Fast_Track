"""Read-only Jira tools for Week 5. Wrap mock_jira; no write tools.

Access is enforced by forwarding X-Allowed-Project to the mock. The app injects
allowed_project from the verified bearer token (W7), not from a client header.
Tools never invent issue fields. Timeouts are retried once, then fail.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Protocol
import httpx
from starlette.testclient import TestClient
from app.mock_jira import app as mock_jira_app
from app.observability import add_tool_traces

TOOL_NAMES = ("get_project_info", "get_sprint_issues", "get_issue_details")
JIRA_ATTEMPTS = 2
_REQUIRED = {
    "get_project_info": {"project_key": str},
    "get_sprint_issues": {"project_key": str, "sprint_id": int},
    "get_issue_details": {"issue_key": str},
}

class JiraAccessDenied(Exception):
    """Mock Jira returned 403 for this allowed_project."""

class JiraNotFound(Exception):
    """Mock Jira returned 404 (unknown project or issue)."""

class JiraUpstreamError(Exception):
    """Unexpected status from mock Jira."""

class JiraArgError(ValueError):
    """Tool arguments failed schema validation; Jira was not called."""

class _HttpLike(Protocol):
    def get(self, url: str, headers: dict[str, str] | None = None) -> Any: ...
    def close(self) -> None: ...

@dataclass
class ToolTrace:
    tool: str
    args: dict[str, Any]
    ok: bool
    status_code: int | None = None
    issue_keys: list[str] = field(default_factory=list)
    error: str | None = None

def _issue_keys_from(payload: Any) -> list[str]:
    if isinstance(payload, list):
        return [i["issue_key"] for i in payload if isinstance(i, dict) and "issue_key" in i]
    if isinstance(payload, dict) and "issue_key" in payload:
        return [payload["issue_key"]]
    return []

def validate_tool_args(name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    """Reject unknown tools, missing fields, extra fields and wrong types before any HTTP call."""
    if name not in TOOL_NAMES:
        raise JiraArgError(f"unknown tool: {name}")
    if not isinstance(arguments, dict):
        raise JiraArgError("tool arguments must be an object")
    spec = _REQUIRED[name]
    extra = set(arguments) - set(spec)
    if extra:
        raise JiraArgError(f"unexpected arguments: {sorted(extra)}")
    out: dict[str, Any] = {}
    for key, typ in spec.items():
        if key not in arguments or arguments[key] is None or arguments[key] == "":
            raise JiraArgError(f"missing argument: {key}")
        value = arguments[key]
        if typ is int:
            if isinstance(value, bool) or not isinstance(value, (int, str)):
                raise JiraArgError(f"{key} must be an integer")
            try:
                value = int(value)
            except (TypeError, ValueError) as exc:
                raise JiraArgError(f"{key} must be an integer") from exc
            if value < 1:
                raise JiraArgError(f"{key} must be >= 1")
        else:
            if not isinstance(value, str):
                raise JiraArgError(f"{key} must be a string")
            value = value.strip()
            if not value:
                raise JiraArgError(f"missing argument: {key}")
            value = value.upper()
        out[key] = value
    return out

class JiraTools:
    """Three read-only tools. Default client hits mock_jira in-process (TestClient)."""

    def __init__(self, allowed_project: str, client: _HttpLike | None = None, base_url: str | None = None):
        if not allowed_project:
            raise ValueError("allowed_project is required")
        self.allowed_project = allowed_project
        self._owns_client = client is None
        if client is not None:
            self.client = client
        elif base_url:
            self.client = httpx.Client(base_url=base_url.rstrip("/"), timeout=30.0)
        else:
            # Sync TestClient: current httpx ASGITransport is async-only.
            self.client = TestClient(mock_jira_app)
        self.traces: list[ToolTrace] = []

    def close(self) -> None:
        if self._owns_client:
            close = getattr(self.client, "close", None)
            if callable(close):
                close()

    def __enter__(self) -> "JiraTools":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _headers(self) -> dict[str, str]:
        return {"X-Allowed-Project": self.allowed_project}

    def _record(self, tool: str, args: dict[str, Any], resp: Any | None, error: str | None) -> ToolTrace:
        payload = None
        status = None
        ok = False
        if resp is not None:
            status = resp.status_code
            ok = resp.status_code == 200
            if ok:
                try:
                    payload = resp.json()
                except Exception:
                    payload = None
        trace = ToolTrace(
            tool=tool, args=dict(args), ok=ok, status_code=status,
            issue_keys=_issue_keys_from(payload) if ok else [], error=error,
        )
        self.traces.append(trace)
        add_tool_traces([trace])
        return trace

    def _get(self, url: str) -> Any:
        last: Exception | None = None
        for attempt in range(1, JIRA_ATTEMPTS + 1):
            try:
                return self.client.get(url, headers=self._headers())
            except (httpx.TimeoutException, TimeoutError) as exc:
                last = exc
                if attempt == JIRA_ATTEMPTS:
                    raise
        raise last  # pragma: no cover

    def _raise_for(self, resp: Any, tool: str, args: dict[str, Any]) -> Any:
        if resp.status_code == 200:
            self._record(tool, args, resp, None)
            return resp.json()
        if resp.status_code == 403:
            self._record(tool, args, resp, "access denied")
            raise JiraAccessDenied("access denied")
        if resp.status_code == 404:
            self._record(tool, args, resp, "not found")
            raise JiraNotFound("not found")
        self._record(tool, args, resp, f"upstream {resp.status_code}")
        raise JiraUpstreamError(f"mock jira returned {resp.status_code}")

    def get_project_info(self, project_key: str) -> dict[str, Any]:
        args = validate_tool_args("get_project_info", {"project_key": project_key})
        resp = self._get(f"/projects/{args['project_key']}")
        return self._raise_for(resp, "get_project_info", args)

    def get_sprint_issues(self, project_key: str, sprint_id: int) -> list[dict[str, Any]]:
        args = validate_tool_args("get_sprint_issues", {"project_key": project_key, "sprint_id": sprint_id})
        resp = self._get(f"/projects/{args['project_key']}/sprints/{args['sprint_id']}/issues")
        return self._raise_for(resp, "get_sprint_issues", args)

    def get_issue_details(self, issue_key: str) -> dict[str, Any]:
        args = validate_tool_args("get_issue_details", {"issue_key": issue_key})
        resp = self._get(f"/issues/{args['issue_key']}")
        return self._raise_for(resp, "get_issue_details", args)

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        """Dispatch by tool name. Used by the agent loop. Invalid args never reach Jira."""
        try:
            args = validate_tool_args(name, arguments)
        except JiraArgError as exc:
            self._record(name if name in TOOL_NAMES else "invalid", dict(arguments or {}), None, str(exc))
            raise
        if name == "get_project_info":
            return self.get_project_info(args["project_key"])
        if name == "get_sprint_issues":
            return self.get_sprint_issues(args["project_key"], args["sprint_id"])
        return self.get_issue_details(args["issue_key"])
