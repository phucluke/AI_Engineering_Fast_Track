"""Postgres store for weekly reports. Each tx() locks one report row until commit.

A status change, its audit row and the outbox row commit together or not at all.
"""
from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
import os
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA = Path(__file__).resolve().parents[2] / "sql" / "reports.sql"
UPDATABLE = frozenset({"status", "version", "content", "reviewer_id", "approved_version", "approved_hash"})

class ReportNotFound(Exception):
    """No report with this id."""

class PgReportTx:
    def __init__(self, conn: psycopg.Connection, report: dict[str, Any]):
        self.conn, self.report = conn, report

    def update(self, **fields: Any) -> None:
        if not fields or not set(fields) <= UPDATABLE:
            raise ValueError("unknown report column")
        cols = ", ".join(f"{k} = %s" for k in fields)  # names come from UPDATABLE, values are bound
        vals = [Jsonb(v) if k == "content" else v for k, v in fields.items()]
        self.conn.execute(
            f"UPDATE weekly_reports SET {cols}, updated_at = now() WHERE report_id = %s",
            (*vals, self.report["report_id"]),
        )
        self.report.update(fields)

    def audit(self, action: str, actor: str, from_status: str | None, to_status: str | None, detail: str | None = None) -> None:
        self.conn.execute(
            """INSERT INTO report_audit (report_id, action, actor, from_status, to_status, version, detail)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (self.report["report_id"], action, actor, from_status, to_status, self.report["version"], detail),
        )

    def record_sent(self, message_id: str, body: str, actor: str) -> None:
        self.conn.execute(
            "INSERT INTO report_outbox (message_id, report_id, version, body, sent_by) VALUES (%s, %s, %s, %s, %s)",
            (message_id, self.report["report_id"], self.report["version"], body, actor),
        )
        self.report["sent_at"] = self.conn.execute(
            "UPDATE weekly_reports SET sent_at = now(), updated_at = now() WHERE report_id = %s RETURNING sent_at",
            (self.report["report_id"],),
        ).fetchone()["sent_at"]

class PgReportStore:
    def __init__(self, dsn: str | None = None):
        self.dsn = dsn or os.environ["DATABASE_URL"]
        self._ready = False

    def _connect(self) -> psycopg.Connection:
        conn = psycopg.connect(self.dsn, connect_timeout=5, row_factory=dict_row)
        if not self._ready:
            conn.execute(SCHEMA.read_text(encoding="utf-8"))
            conn.commit()
            self._ready = True
        return conn

    def ensure_schema(self) -> None:
        self._connect().close()

    def create(self, report: dict[str, Any], run: dict[str, Any]) -> None:
        """Insert the draft, its first audit row and the run trace in one transaction."""
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO weekly_reports (report_id, project_id, sprint_id, as_of, status, version, content, created_by)
                   VALUES (%s, %s, %s, %s, 'draft', 1, %s, %s)""",
                (report["report_id"], report["project_id"], report["sprint_id"], report["as_of"],
                 Jsonb(report["content"]), report["created_by"]),
            )
            conn.execute(
                """INSERT INTO report_audit (report_id, action, actor, to_status, version, detail)
                   VALUES (%s, 'create', %s, 'draft', 1, %s)""",
                (report["report_id"], report["created_by"], f"run {run['run_id']}"),
            )
            self._insert_run(conn, run, report["report_id"])

    def save_failed_run(self, run: dict[str, Any]) -> None:
        with self._connect() as conn:
            self._insert_run(conn, run, None)

    @staticmethod
    def _insert_run(conn: psycopg.Connection, run: dict[str, Any], report_id: str | None) -> None:
        conn.execute(
            """INSERT INTO report_runs (run_id, project_id, status, failed_step, report_id, steps)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (run["run_id"], run["project_id"], run["status"], run["failed_step"], report_id, Jsonb(run["steps"])),
        )

    def get(self, report_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM weekly_reports WHERE report_id = %s", (report_id,)).fetchone()
        if row is None:
            raise ReportNotFound(report_id)
        return row

    @contextmanager
    def tx(self, report_id: str) -> Iterator[PgReportTx]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM weekly_reports WHERE report_id = %s FOR UPDATE", (report_id,)).fetchone()
            if row is None:
                raise ReportNotFound(report_id)
            yield PgReportTx(conn, row)

    def audit_log(self, report_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT action, actor, from_status, to_status, version, detail, at FROM report_audit WHERE report_id = %s ORDER BY audit_id",
                (report_id,),
            ).fetchall()

    def outbox(self, report_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM report_outbox WHERE report_id = %s", (report_id,)).fetchall()

    def run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            return conn.execute("SELECT * FROM report_runs WHERE run_id = %s", (run_id,)).fetchone()

    def count_reports(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT count(*) AS n FROM weekly_reports").fetchone()["n"]
