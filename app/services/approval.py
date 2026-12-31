"""Approval rules for weekly reports (Week 6 / F04). Pure functions, no I/O, no LLM.

require_approved() is the only gate in front of an outbound action. It reads the
stored report, never a claim made by the caller or by the model.
"""
from __future__ import annotations
from typing import Any
import hashlib, json

# Teaching registry: who may decide for which project. The id arrives in a header, so it
# is not authenticated yet. W7 replaces the header with a verified identity.
REVIEWERS = {"ALPHA": {"pm-alpha"}, "BETA": {"pm-beta"}, "GAMMA": {"pm-gamma"}}

TRANSITIONS = {
    ("draft", "submit"): "awaiting_review",
    ("awaiting_review", "approve"): "approved",
    ("awaiting_review", "reject"): "rejected",
    ("draft", "edit"): "draft",
    ("awaiting_review", "edit"): "draft",  # changed text must be submitted again
}
# Jira is read-only in this program, so there is no "update_jira" here: it stays denied even when approved.
OUTBOUND_ACTIONS = frozenset({"send"})

class ApprovalError(Exception):
    """Base class. The message is safe to return to the caller."""

class AccessDenied(ApprovalError):
    """Caller is not allowed to see this project's report."""

class ReviewerNotAllowed(ApprovalError):
    """Actor is not a registered reviewer for this project."""

class InvalidTransition(ApprovalError):
    """The action is not allowed from the current status."""

class VersionConflict(ApprovalError):
    """The caller looked at another version of the report."""

class ApprovalRequired(ApprovalError):
    """Outbound action attempted without a valid approval."""

class AlreadySent(ApprovalError):
    """The report was sent before."""

def next_status(status: str, action: str) -> str:
    try:
        return TRANSITIONS[(status, action)]
    except KeyError:
        raise InvalidTransition(f"cannot {action} a report in status {status}") from None

def content_hash(content: dict[str, Any]) -> str:
    raw = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def require_project(report: dict[str, Any], allowed_project: str) -> None:
    if report["project_id"] != allowed_project:
        raise AccessDenied("access denied")

def require_reviewer(project_id: str, actor: str) -> None:
    if actor not in REVIEWERS.get(project_id, set()):
        raise ReviewerNotAllowed("actor is not a reviewer for this project")

def require_version(report: dict[str, Any], version: int) -> None:
    if report["version"] != version:
        raise VersionConflict(f"report is at version {report['version']}, not {version}")

def require_approved(report: dict[str, Any], action: str) -> None:
    """Block every outbound action unless this exact content was approved by a reviewer."""
    if action not in OUTBOUND_ACTIONS:
        raise ApprovalRequired(f"action {action} is not permitted")
    if report["status"] != "approved":
        raise ApprovalRequired(f"approval required: status is {report['status']}")
    if not report["reviewer_id"] or report["approved_version"] != report["version"]:
        raise ApprovalRequired("approval required: this version was not approved")
    if report["approved_hash"] != content_hash(report["content"]):
        raise ApprovalRequired("approval required: content changed after approval")
