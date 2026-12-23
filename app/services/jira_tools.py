"""Read-only Jira tools for Week 5. Wrap mock_jira; no write tools.

Access is enforced by forwarding X-Allowed-Project to the mock. Callers inject
allowed_project from the request header. Tools never invent issue fields.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Protocol
import httpx
from starlette.testclient import TestClient
from app.mock_jira import app as mock_jira_app

TOOL_NAMES = ("get_project_info", "get_sprint_issues", "get_issue_details")

class JiraAccessDenied(Exception):
    """Mock Jira returned 403 for this allowed_project."""

class JiraNotFound(Exception):
    """Mock Jira returned 404 (unknown project or issue)."""

class JiraUpstreamError(Exception):
    """Unexpected status from mock Jira."""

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
        return trace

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
        args = {"project_key": project_key}
        resp = self.client.get(f"/projects/{project_key}", headers=self._headers())
        return self._raise_for(resp, "get_project_info", args)

    def get_sprint_issues(self, project_key: str, sprint_id: int) -> list[dict[str, Any]]:
        args = {"project_key": project_key, "sprint_id": int(sprint_id)}
        resp = self.client.get(
            f"/projects/{project_key}/sprints/{int(sprint_id)}/issues", headers=self._headers(),
        )
        return self._raise_for(resp, "get_sprint_issues", args)

    def get_issue_details(self, issue_key: str) -> dict[str, Any]:
        args = {"issue_key": issue_key}
        resp = self.client.get(f"/issues/{issue_key}", headers=self._headers())
        return self._raise_for(resp, "get_issue_details", args)

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        """Dispatch by tool name. Used by the agent loop."""
        if name == "get_project_info":
            return self.get_project_info(str(arguments["project_key"]))
        if name == "get_sprint_issues":
            return self.get_sprint_issues(str(arguments["project_key"]), int(arguments["sprint_id"]))
        if name == "get_issue_details":
            return self.get_issue_details(str(arguments["issue_key"]))
        raise ValueError(f"unknown tool: {name}")
