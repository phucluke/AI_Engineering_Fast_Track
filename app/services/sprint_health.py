"""Sprint health from issue records. Overdue and blockers are computed in Python.

The model must not invent overdue/blocker lists; it only summarizes these rows.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

DONE_STATUSES = frozenset({"Done"})

@dataclass(frozen=True)
class IssueEvidence:
    issue_key: str
    status: str
    assignee: str | None
    due_date: str | None
    blocker: str | None
    summary: str
    reason: str  # overdue | blocked | overdue+blocked

@dataclass(frozen=True)
class SprintHealth:
    project_key: str
    sprint_id: int
    as_of: str
    issue_count: int
    overdue: list[IssueEvidence]
    blocked: list[IssueEvidence]

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_key": self.project_key,
            "sprint_id": self.sprint_id,
            "as_of": self.as_of,
            "issue_count": self.issue_count,
            "overdue": [asdict(x) for x in self.overdue],
            "blocked": [asdict(x) for x in self.blocked],
        }

def is_overdue(issue: dict[str, Any], as_of: date) -> bool:
    raw = issue.get("due_date")
    if not raw or issue.get("status") in DONE_STATUSES:
        return False
    try:
        due = date.fromisoformat(str(raw)[:10])
    except ValueError:
        return False
    return due < as_of

def is_blocked(issue: dict[str, Any]) -> bool:
    if issue.get("status") == "Blocked":
        return True
    blocker = issue.get("blocker")
    return bool(blocker) and str(blocker).strip() not in ("", "null", "None")

def _evidence(issue: dict[str, Any], overdue: bool, blocked: bool) -> IssueEvidence:
    if overdue and blocked:
        reason = "overdue+blocked"
    elif overdue:
        reason = "overdue"
    else:
        reason = "blocked"
    return IssueEvidence(
        issue_key=issue["issue_key"],
        status=issue.get("status") or "",
        assignee=issue.get("assignee"),
        due_date=issue.get("due_date"),
        blocker=issue.get("blocker"),
        summary=issue.get("summary") or "",
        reason=reason,
    )

def analyze_sprint(
    issues: list[dict[str, Any]],
    project_key: str,
    sprint_id: int,
    as_of: date | None = None,
) -> SprintHealth:
    """Classify overdue and blocked issues. Input must be records from get_sprint_issues."""
    as_of = as_of or date.today()
    overdue: list[IssueEvidence] = []
    blocked: list[IssueEvidence] = []
    seen_overdue: set[str] = set()
    seen_blocked: set[str] = set()
    for issue in issues:
        ov = is_overdue(issue, as_of)
        bl = is_blocked(issue)
        if ov and issue["issue_key"] not in seen_overdue:
            overdue.append(_evidence(issue, True, bl))
            seen_overdue.add(issue["issue_key"])
        if bl and issue["issue_key"] not in seen_blocked:
            blocked.append(_evidence(issue, ov, True))
            seen_blocked.add(issue["issue_key"])
    overdue.sort(key=lambda x: x.issue_key)
    blocked.sort(key=lambda x: x.issue_key)
    return SprintHealth(
        project_key=project_key,
        sprint_id=sprint_id,
        as_of=as_of.isoformat(),
        issue_count=len(issues),
        overdue=overdue,
        blocked=blocked,
    )
