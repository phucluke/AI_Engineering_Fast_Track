"""W7 Jira tool validation and bounded timeout retry. No network."""
import httpx
import pytest
from app.services.jira_tools import JiraArgError, JiraTools, validate_tool_args
from report_fakes import FlakyJiraClient

def test_malformed_tool_args_are_rejected_before_jira():
    with JiraTools(allowed_project="ALPHA") as tools:
        with pytest.raises(JiraArgError):
            tools.call("get_sprint_issues", {"project_key": "ALPHA"})
        with pytest.raises(JiraArgError):
            tools.call("get_issue_details", {"issue_key": 12})
        with pytest.raises(JiraArgError):
            tools.call("update_issue", {"issue_key": "ALPHA-101"})
        assert all(not t.ok for t in tools.traces)
        assert tools.traces[0].error

def test_validate_tool_args_normalizes_keys():
    assert validate_tool_args("get_sprint_issues", {"project_key": "alpha", "sprint_id": "12"}) == {
        "project_key": "ALPHA", "sprint_id": 12}

def test_jira_timeout_is_retried_once_then_succeeds():
    fc = FlakyJiraClient(httpx.ReadTimeout("slow"), 1)
    with JiraTools(allowed_project="ALPHA", client=fc) as tools:
        rows = tools.get_sprint_issues("ALPHA", 12)
    assert len(rows) == 10 and fc.calls == 2

def test_jira_timeout_fails_after_two_attempts():
    fc = FlakyJiraClient(httpx.ReadTimeout("slow"), 9)
    with JiraTools(allowed_project="ALPHA", client=fc) as tools:
        with pytest.raises(httpx.TimeoutException):
            tools.get_sprint_issues("ALPHA", 12)
    assert fc.calls == 2
