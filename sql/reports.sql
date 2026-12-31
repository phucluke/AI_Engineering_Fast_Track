-- Week 6 schema: weekly reports, approval audit, outbox, workflow runs.
-- Applied by app/services/report_store.py::PgReportStore.ensure_schema (idempotent).
CREATE TABLE IF NOT EXISTS weekly_reports (
  report_id        TEXT PRIMARY KEY,
  project_id       TEXT NOT NULL,
  sprint_id        INT NOT NULL,
  as_of            DATE NOT NULL,
  status           TEXT NOT NULL CHECK (status IN ('draft','awaiting_review','approved','rejected')),
  version          INT NOT NULL DEFAULT 1,     -- +1 on every edit
  content          JSONB NOT NULL,
  created_by       TEXT NOT NULL,
  reviewer_id      TEXT,                       -- who approved or rejected
  approved_version INT,
  approved_hash    TEXT,                       -- sha256 of the content the reviewer approved
  sent_at          TIMESTAMPTZ,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  -- Second barrier behind require_approved(): the DB itself refuses a sent, unapproved report.
  CONSTRAINT sent_requires_approval CHECK (sent_at IS NULL OR (status = 'approved' AND reviewer_id IS NOT NULL))
);

-- The application only inserts into this table.
CREATE TABLE IF NOT EXISTS report_audit (
  audit_id    BIGSERIAL PRIMARY KEY,
  report_id   TEXT NOT NULL REFERENCES weekly_reports(report_id),
  action      TEXT NOT NULL,
  actor       TEXT NOT NULL,
  from_status TEXT,
  to_status   TEXT,
  version     INT NOT NULL,
  detail      TEXT,
  at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS report_audit_report_idx ON report_audit (report_id, audit_id);

-- UNIQUE report_id: one report can be sent once.
CREATE TABLE IF NOT EXISTS report_outbox (
  message_id TEXT PRIMARY KEY,
  report_id  TEXT NOT NULL UNIQUE REFERENCES weekly_reports(report_id),
  version    INT NOT NULL,
  body       TEXT NOT NULL,
  sent_by    TEXT NOT NULL,
  sent_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per workflow run, including failed runs (report_id stays NULL).
CREATE TABLE IF NOT EXISTS report_runs (
  run_id      TEXT PRIMARY KEY,
  project_id  TEXT NOT NULL,
  status      TEXT NOT NULL CHECK (status IN ('ok','failed')),
  failed_step TEXT,
  report_id   TEXT REFERENCES weekly_reports(report_id),
  steps       JSONB NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
