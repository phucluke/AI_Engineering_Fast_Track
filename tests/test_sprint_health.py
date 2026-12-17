"""Pure-Python overdue / blocker classification (Week 5)."""
import json
from datetime import date
from pathlib import Path
from app.services.sprint_health import analyze_sprint, is_blocked, is_overdue

ROOT = Path(__file__).resolve().parents[1]
ISSUES = json.loads((ROOT / "data/jira/issues.json").read_text())
ALPHA = [i for i in ISSUES if i["project_id"] == "ALPHA" and i["sprint_id"] == 12]

def test_overdue_excludes_done_even_if_past_due():
    done = next(i for i in ALPHA if i["status"] == "Done")
    assert is_overdue(done, date(2026, 12, 17)) is False

def test_overdue_before_due_date_is_false():
    open_issue = next(i for i in ALPHA if i["issue_key"] == "ALPHA-102")  # due 2026-11-17
    assert is_overdue(open_issue, date(2026, 11, 17)) is False
    assert is_overdue(open_issue, date(2026, 11, 18)) is True

def test_blocked_by_status_or_field():
    blocked = next(i for i in ALPHA if i["issue_key"] == "ALPHA-103")
    assert is_blocked(blocked) is True
    clear = next(i for i in ALPHA if i["issue_key"] == "ALPHA-101")
    assert is_blocked(clear) is False

def test_analyze_sprint_as_of_dec_01():
    health = analyze_sprint(ALPHA, "ALPHA", 12, as_of=date(2026, 12, 1))
    assert health.issue_count == 10
    assert [x.issue_key for x in health.overdue] == ["ALPHA-102", "ALPHA-103", "ALPHA-105", "ALPHA-107"]
    assert [x.issue_key for x in health.blocked] == ["ALPHA-103", "ALPHA-107"]
    # Every evidence row must come from the source record.
    by_key = {i["issue_key"]: i for i in ALPHA}
    for row in health.overdue + health.blocked:
        src = by_key[row.issue_key]
        assert row.status == src["status"]
        assert row.assignee == src["assignee"]
        assert row.due_date == src["due_date"]
        assert row.blocker == src["blocker"]

def test_analyze_sprint_evidence_traceable_to_json():
    health = analyze_sprint(ALPHA, "ALPHA", 12, as_of=date(2026, 12, 17))
    src_keys = {i["issue_key"] for i in ALPHA}
    for row in health.overdue + health.blocked:
        assert row.issue_key in src_keys
