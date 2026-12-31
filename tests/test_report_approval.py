"""Review and send (F04). Every lifecycle test runs on the in-memory store and on real Postgres.

The Postgres half is skipped when the DB is down (docker compose up -d db); the in-memory half always runs.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, uuid
import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from app.main import app
from app.routes.reports import get_channel, get_report_store
from app.services import approval as ap
from app.services.report_store import PgReportStore
from report_fakes import FakeChannel, MemoryReportStore

DSN = os.environ.get("DATABASE_URL", "postgresql://training:training@localhost:5432/aibootcamp")
PM = {"X-Allowed-Project": "ALPHA", "X-User-Id": "pm-alpha"}
DEV = {"X-Allowed-Project": "ALPHA", "X-User-Id": "dev-1"}
BETA = {"X-Allowed-Project": "BETA", "X-User-Id": "pm-beta"}

def _db_up():
    try:
        psycopg.connect(DSN, connect_timeout=2).close()
        return True
    except Exception:
        return False

def _content():
    src = [{"id": "JIRA:ALPHA-103", "project_id": "ALPHA", "type": "jira", "issue_key": "ALPHA-103", "status": "Blocked",
            "assignee": "Chi", "due_date": "2026-11-17"}]
    c = {s: [] for s in ("summary", "progress", "completed", "blockers", "risks", "next_actions", "uncertain")}
    c["blockers"] = [{"id": "F1", "text": "ALPHA-103 is blocked.", "sources": ["JIRA:ALPHA-103"], "origin": "python"}]
    return {"project_key": "ALPHA", "sprint_id": 12, "as_of": "2026-12-01", **c, "sources": src}

@pytest.fixture(params=["memory", pytest.param("postgres", marks=pytest.mark.skipif(not _db_up(), reason="DB not reachable"))])
def store(request):
    s = MemoryReportStore() if request.param == "memory" else PgReportStore(DSN)
    s.rid = f"RPT-test-{uuid.uuid4().hex[:10]}"
    s.create({"report_id": s.rid, "project_id": "ALPHA", "sprint_id": 12, "as_of": "2026-12-01", "content": _content(),
              "created_by": "dev-1"}, {"run_id": f"RUN-{s.rid}", "project_id": "ALPHA", "status": "ok", "failed_step": None, "steps": []})
    yield s
    if request.param == "postgres":
        with psycopg.connect(DSN) as conn:
            for t in ("report_outbox", "report_audit", "report_runs", "weekly_reports"):
                conn.execute(f"DELETE FROM {t} WHERE report_id = %s", (s.rid,))

@pytest.fixture
def channel(): return FakeChannel()

@pytest.fixture
def api(store, channel):
    app.dependency_overrides.update({get_report_store: lambda: store, get_channel: lambda: channel})
    c = TestClient(app)
    def call(action, headers=PM, version=1, **body):
        url = f"/reports/{store.rid}"
        if action == "edit": return c.patch(url, json={"version": version, "sections": body["sections"]}, headers=headers)
        if action == "send": return c.post(f"{url}/send", headers=headers)
        if action in ("get", "audit"): return c.get(url + ("/audit" if action == "audit" else ""), headers=headers)
        return c.post(f"{url}/{action}", json={"version": version, **body}, headers=headers)
    yield call
    app.dependency_overrides.clear()

def actions(store): return [a["action"] for a in store.audit_log(store.rid)]

def test_happy_path_and_audit_log(api, store, channel):
    assert api("submit", DEV).json()["status"] == "awaiting_review"
    r = api("approve").json()
    assert (r["status"], r["reviewer_id"]) == ("approved", "pm-alpha")
    r = api("send")
    assert r.status_code == 200 and r.json()["sent_at"]
    assert len(channel.delivered) == 1 and "ALPHA-103" in channel.delivered[0][1]
    assert len(store.outbox(store.rid)) == 1
    assert actions(store) == ["create", "submit", "approve", "send"]
    assert [a["actor"] for a in api("audit").json()] == ["dev-1", "dev-1", "pm-alpha", "pm-alpha"]

# --- the gate: send is blocked in every status except approved ---

@pytest.mark.parametrize("steps", [[], ["submit"], ["submit", "reject"]], ids=["draft", "awaiting_review", "rejected"])
def test_send_is_blocked_unless_approved(api, store, channel, steps):
    for s in steps:
        assert api(s, **({"reason": "wrong risk"} if s == "reject" else {})).status_code == 200
    r = api("send")
    assert r.status_code == 409 and "approval required" in r.json()["detail"]
    assert channel.delivered == [] and store.outbox(store.rid) == [] and store.get(store.rid)["sent_at"] is None
    assert actions(store)[-1] == "send_denied"

def test_draft_cannot_be_approved_directly(api, store):
    assert api("approve").status_code == 409
    assert store.get(store.rid)["status"] == "draft"

def test_only_a_registered_reviewer_decides_or_sends(api, store, channel):
    api("submit", DEV)
    assert api("approve", DEV).status_code == 403
    assert api("reject", DEV, reason="no").status_code == 403
    api("approve")
    assert api("send", DEV).status_code == 403
    assert channel.delivered == [] and store.get(store.rid)["sent_at"] is None

def test_other_project_cannot_read_or_act(api, store, channel):
    api("submit", DEV)
    for action, body in [("get", {}), ("audit", {}), ("approve", {}), ("reject", {"reason": "x"}), ("submit", {}),
                         ("send", {}), ("edit", {"sections": {"risks": ["x"]}})]:
        r = api(action, BETA, **body)
        assert r.status_code == 403 and r.json() == {"detail": "access denied"}
    assert store.get(store.rid)["status"] == "awaiting_review" and channel.delivered == []

# --- approval is tied to the content that was reviewed ---

def test_edit_during_review_returns_to_draft_and_old_version_cannot_be_approved(api, store):
    api("submit", DEV)
    r = api("edit", sections={"risks": ["Vendor may be late."]}).json()
    assert (r["status"], r["version"]) == ("draft", 2)
    assert api("approve", version=1).status_code == 409
    api("submit", version=2)
    assert api("approve", version=1).status_code == 409
    assert api("approve", version=2).status_code == 200

def test_approved_or_rejected_report_cannot_be_edited(api, store):
    api("submit")
    api("approve")
    assert api("edit", sections={"risks": ["x"]}).status_code == 409
    assert store.get(store.rid)["version"] == 1

def test_content_changed_behind_the_api_after_approval_is_not_sent(api, store, channel):
    api("submit")
    api("approve")
    with store.tx(store.rid) as tx:
        c = tx.report["content"]
        c["blockers"][0]["text"] = "No blockers."
        tx.update(content=c)
    r = api("send")
    assert r.status_code == 409 and "content changed" in r.json()["detail"] and channel.delivered == []

def test_edited_line_is_attributed_to_the_editor_and_unchanged_line_keeps_its_source(api):
    r = api("edit", sections={"blockers": ["ALPHA-103 is blocked.", "ALPHA-103 is resolved."]}).json()
    kept, new = r["content"]["blockers"]
    assert kept["sources"] == ["JIRA:ALPHA-103"]
    assert new["sources"] == ["HUMAN:pm-alpha@v2"] and new["origin"] == "human"

# --- delivery ---

def test_delivery_failure_leaves_report_unsent_and_can_be_retried(api, store, channel):
    api("submit")
    api("approve")
    channel.error = TimeoutError("smtp")
    assert api("send").status_code == 502
    assert store.get(store.rid)["sent_at"] is None and store.outbox(store.rid) == []
    assert actions(store)[-1] == "send_failed"
    channel.error = None
    assert api("send").status_code == 200
    assert len(channel.delivered) == 1

def test_second_send_is_refused(api, channel):
    api("submit")
    api("approve")
    assert api("send").status_code == 200
    assert api("send").status_code == 409
    assert len(channel.delivered) == 1

def test_parallel_sends_deliver_once(api, store, channel):
    if isinstance(store, MemoryReportStore):
        pytest.skip("row locking is a Postgres property")
    api("submit")
    api("approve")
    with ThreadPoolExecutor(5) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: api("send"), range(5)))
    assert codes == [200, 409, 409, 409, 409] and len(channel.delivered) == 1

def test_database_refuses_a_sent_but_unapproved_row(store):
    if isinstance(store, MemoryReportStore):
        pytest.skip("CHECK constraint is a Postgres property")
    with pytest.raises(psycopg.errors.CheckViolation), psycopg.connect(DSN) as conn:
        conn.execute("UPDATE weekly_reports SET sent_at = now() WHERE report_id = %s", (store.rid,))

# --- rules and structure ---

def test_caller_cannot_claim_approval_in_the_body(api, store):
    r = api("submit", status="approved")
    assert r.status_code == 422 and store.get(store.rid)["status"] == "draft"

def test_jira_update_is_denied_even_when_approved():
    c = _content()
    report = {"status": "approved", "reviewer_id": "pm-alpha", "version": 1, "approved_version": 1,
              "approved_hash": ap.content_hash(c), "content": c}
    ap.require_approved(report, "send")
    with pytest.raises(ap.ApprovalRequired):
        ap.require_approved(report, "update_jira")

def test_only_report_service_send_calls_the_channel():
    hits = [(p.name, line.strip()) for p in (ROOT / "app").rglob("*.py")
            for line in p.read_text(encoding="utf-8").splitlines() if ".deliver(" in line and "channel.deliver()." not in line]
    assert hits == [("report_service.py", "message_id = self.channel.deliver(report_id, body)")]

def test_unknown_report_is_404(api):
    assert TestClient(app).get("/reports/RPT-nope", headers=PM).status_code == 404
