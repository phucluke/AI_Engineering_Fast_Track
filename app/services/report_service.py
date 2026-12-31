"""Report lifecycle (Week 6 / F04): edit, submit, approve, reject, send.

Checks run inside the transaction that holds the row lock, so a report cannot change
between the approval check and the send. Refused attempts are written to the audit log.
"""
from __future__ import annotations
from typing import Any, Protocol
import logging, uuid
from app.services import approval as ap
from app.services.report_content import apply_edit, render_markdown

log = logging.getLogger(__name__)

class DeliveryError(Exception):
    """The channel did not confirm delivery. The report stays approved and unsent."""

class Channel(Protocol):
    def deliver(self, report_id: str, body: str) -> str: ...

class TrainingOutboxChannel:
    """No real email. The message is only stored in report_outbox."""
    def deliver(self, report_id: str, body: str) -> str:
        return f"MSG-{uuid.uuid4().hex[:12]}"

class ReportService:
    def __init__(self, store: Any, channel: Channel | None = None):
        self.store, self.channel = store, channel or TrainingOutboxChannel()

    def get(self, report_id: str, allowed_project: str) -> dict[str, Any]:
        report = self.store.get(report_id)
        ap.require_project(report, allowed_project)
        return report

    def audit_log(self, report_id: str, allowed_project: str) -> list[dict[str, Any]]:
        self.get(report_id, allowed_project)
        return self.store.audit_log(report_id)

    def edit(self, report_id: str, allowed_project: str, actor: str, version: int, edits: dict[str, list[str]]) -> dict[str, Any]:
        def change(tx: Any) -> None:
            new = tx.report["version"] + 1
            content = apply_edit(tx.report["content"], edits, actor, new)
            self._move(tx, "edit", actor, f"sections: {', '.join(sorted(edits))}", version=new, content=content)
        return self._guarded("edit", report_id, allowed_project, actor, version, change)

    def submit(self, report_id: str, allowed_project: str, actor: str, version: int) -> dict[str, Any]:
        return self._guarded("submit", report_id, allowed_project, actor, version,
                             lambda tx: self._move(tx, "submit", actor))

    def approve(self, report_id: str, allowed_project: str, actor: str, version: int) -> dict[str, Any]:
        def change(tx: Any) -> None:
            ap.require_reviewer(tx.report["project_id"], actor)
            self._move(tx, "approve", actor, reviewer_id=actor, approved_version=tx.report["version"],
                       approved_hash=ap.content_hash(tx.report["content"]))
        return self._guarded("approve", report_id, allowed_project, actor, version, change)

    def reject(self, report_id: str, allowed_project: str, actor: str, version: int, reason: str) -> dict[str, Any]:
        def change(tx: Any) -> None:
            ap.require_reviewer(tx.report["project_id"], actor)
            self._move(tx, "reject", actor, reason, reviewer_id=actor)
        return self._guarded("reject", report_id, allowed_project, actor, version, change)

    def send(self, report_id: str, allowed_project: str, actor: str) -> dict[str, Any]:
        """The only code path that calls channel.deliver()."""
        def change(tx: Any) -> None:
            ap.require_approved(tx.report, "send")
            ap.require_reviewer(tx.report["project_id"], actor)
            if tx.report["sent_at"] is not None:
                raise ap.AlreadySent("report was already sent")
            body = render_markdown(tx.report["content"])
            try:
                message_id = self.channel.deliver(report_id, body)
            except Exception as exc:
                raise DeliveryError("delivery failed; report was not marked as sent") from exc
            tx.record_sent(message_id, body, actor)
            tx.audit("send", actor, "approved", "approved", message_id)
        return self._guarded("send", report_id, allowed_project, actor, None, change)

    @staticmethod
    def _move(tx: Any, action: str, actor: str, detail: str | None = None, **fields: Any) -> None:
        before = tx.report["status"]
        after = ap.next_status(before, action)
        tx.update(status=after, **fields)
        tx.audit(action, actor, before, after, detail)

    def _guarded(self, action: str, report_id: str, allowed_project: str, actor: str, version: int | None, change: Any) -> dict[str, Any]:
        try:
            with self.store.tx(report_id) as tx:
                ap.require_project(tx.report, allowed_project)
                if version is not None:
                    ap.require_version(tx.report, version)
                change(tx)
                return dict(tx.report)
        except (ap.ApprovalError, DeliveryError) as exc:
            outcome = "failed" if isinstance(exc, DeliveryError) else "denied"
            log.warning("report %s: %s %s (%s)", report_id, action, outcome, type(exc).__name__)
            # The first transaction rolled back, so record the attempt in its own one.
            with self.store.tx(report_id) as tx:
                tx.audit(f"{action}_{outcome}", actor, tx.report["status"], tx.report["status"], str(exc))
            raise
