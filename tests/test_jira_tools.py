"""Unit tests for the three read-only Jira tools (Week 5)."""
import json
from pathlib import Path
import pytest
from app.services.jira_tools import JiraAccessDenied, JiraNotFound, JiraTools

ROOT = Path(__file__).resolve().parents[1]
ISSUES = json.loads((ROOT / "data/jira/issues.json").read_text())

def test_get_project_info_ok():
    with JiraTools(allowed_project="ALPHA") as tools:
        info = tools.get_project_info("ALPHA")
    assert info == {"project_key": "ALPHA", "issue_count": 10}
    assert tools.traces[-1].ok and tools.traces[-1].tool == "get_project_info"

def test_get_sprint_issues_ok_and_matches_source():
    with JiraTools(allowed_project="BETA") as tools:
        rows = tools.get_sprint_issues("BETA", 12)
    assert len(rows) == 10
    by_key = {i["issue_key"]: i for i in ISSUES if i["project_id"] == "BETA"}
    for row in rows:
        src = by_key[row["issue_key"]]
        assert row["status"] == src["status"]
        assert row["assignee"] == src["assignee"]
        assert row["due_date"] == src["due_date"]
        assert row["blocker"] == src["blocker"]
    assert tools.traces[-1].issue_keys == [r["issue_key"] for r in rows]

def test_get_issue_details_ok():
    with JiraTools(allowed_project="GAMMA") as tools:
        issue = tools.get_issue_details("GAMMA-103")
    src = next(i for i in ISSUES if i["issue_key"] == "GAMMA-103")
    assert issue["issue_key"] == src["issue_key"]
    assert issue["status"] == src["status"]
    assert issue["blocker"] == src["blocker"]
    assert tools.traces[-1].issue_keys == ["GAMMA-103"]

def test_cross_project_get_sprint_issues_denied():
    with JiraTools(allowed_project="ALPHA") as tools:
        with pytest.raises(JiraAccessDenied):
            tools.get_sprint_issues("BETA", 12)
    assert tools.traces[-1].ok is False and tools.traces[-1].status_code == 403

def test_cross_project_get_project_info_denied():
    with JiraTools(allowed_project="BETA") as tools:
        with pytest.raises(JiraAccessDenied):
            tools.get_project_info("ALPHA")

def test_cross_project_get_issue_details_denied():
    with JiraTools(allowed_project="ALPHA") as tools:
        with pytest.raises(JiraAccessDenied):
            tools.get_issue_details("GAMMA-103")
    assert tools.traces[-1].error == "access denied"
    assert tools.traces[-1].issue_keys == []

def test_unknown_issue_404():
    with JiraTools(allowed_project="ALPHA") as tools:
        with pytest.raises(JiraNotFound):
            tools.get_issue_details("ALPHA-999")

def test_call_dispatch():
    with JiraTools(allowed_project="ALPHA") as tools:
        info = tools.call("get_project_info", {"project_key": "ALPHA"})
    assert info["project_key"] == "ALPHA"

def test_no_write_surface_on_mock():
    """Tools module only exposes the three read names."""
    from app.services import jira_tools as mod
    assert mod.TOOL_NAMES == ("get_project_info", "get_sprint_issues", "get_issue_details")
    assert not hasattr(JiraTools, "create_issue")
    assert not hasattr(JiraTools, "update_issue")
