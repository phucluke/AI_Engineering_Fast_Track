"""Weekly report draft (F03): content, sources, model text checks, injected failures. No network, no DB."""
from datetime import date
from types import SimpleNamespace
import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from openai import APITimeoutError, RateLimitError
from app.main import app
from app.routes.ask import get_answerer
from app.routes.reports import get_channel, get_jira_factory, get_report_store, get_writer
from app.routes.search import get_search_service
from app.services.jira_tools import JiraTools
from app.services.llm import InvalidModelOutputError, UpstreamRateLimitError, UpstreamTimeoutError
from app.services.rag_answer import REFUSAL, AnswerResult
from app.services.report_content import SECTIONS, ContentBuilder, UnsourcedContent, check_sources, unsupported
from app.services.report_workflow import WeeklyReportWorkflow, WorkflowFailed
from app.services.report_writer import DraftText, ReportWriter
from report_fakes import FakeAnswerer, FakeVectorStore, FakeWriter, FlakyJiraClient, cite, world
from auth_helpers import auth

PM = auth("pm-alpha")

def client(w):
    app.dependency_overrides.update({
        get_search_service: lambda: w.search, get_answerer: lambda: w.answerer, get_writer: lambda: w.writer,
        get_jira_factory: lambda: w.jira, get_report_store: lambda: w.store, get_channel: lambda: w.channel})
    return TestClient(app)

@pytest.fixture(autouse=True)
def _reset():
    yield
    app.dependency_overrides.clear()

def create(c, project="ALPHA", headers=PM, sprint=12, as_of="2026-12-01"):
    return c.post("/reports/weekly", json={"project_key": project, "sprint_id": sprint, "as_of": as_of}, headers=headers)

def texts(content, section): return " | ".join(i["text"] for i in content[section])

# --- content ---

def test_draft_has_every_section_and_starts_as_draft():
    w = world()
    r = create(client(w))
    assert r.status_code == 201
    body = r.json()
    assert (body["status"], body["version"], body["sent_at"]) == ("draft", 1, None)
    assert [s["step"] for s in body["run"]["steps"]] == [
        "collect_documents", "collect_sprint", "analyze", "write_text", "save_draft"]
    c = body["content"]
    assert set(SECTIONS) <= set(c)
    assert "2 of 10 issues are Done" in texts(c, "progress")
    assert "ALPHA-101" in texts(c, "completed") and "ALPHA-106" in texts(c, "completed")
    assert "ALPHA-103" in texts(c, "blockers") and "ALPHA-107" in texts(c, "blockers")
    assert "ALPHA-102 is overdue" in texts(c, "risks") and "ALPHA-105 is overdue" in texts(c, "risks")
    assert w.channel.delivered == []

def test_every_item_has_a_source_from_the_same_project():
    c = create(client(world())).json()["content"]
    known = {s["id"]: s for s in c["sources"]}
    items = [i for s in SECTIONS for i in c[s]]
    assert items and all(i["sources"] and set(i["sources"]) <= set(known) for i in items)
    assert {s["project_id"] for s in known.values()} == {"ALPHA"}

def test_missing_document_fact_is_reported_as_unconfirmed():
    w = world(answerer=FakeAnswerer({"UAT": AnswerResult("no_evidence", REFUSAL)}))
    c = create(client(w)).json()["content"]
    assert "UAT sign-off date: not found" in texts(c, "uncertain")
    assert "UAT" not in texts(c, "progress")

@pytest.mark.parametrize("status", ["conflict", "answered"])  # code detects different dates even if the model does not
def test_conflicting_dates_are_not_resolved_and_both_are_cited(status):
    two = AnswerResult(status, "x", [cite("PM-03", quote="Planned release: 2026-12-03."), cite("REQ-04", quote="Planned release: 2026-12-10.")])
    c = create(client(world(answerer=FakeAnswerer({"release": two})))).json()["content"]
    item = next(i for i in c["uncertain"] if "disagree" in i["text"])
    assert "2026-12-03" in item["text"] and "2026-12-10" in item["text"]
    assert item["sources"] == ["DOC:PM-03#0", "DOC:REQ-04#0"]
    assert "Planned release" not in texts(c, "risks")

def test_passed_uat_date_does_not_claim_sign_off():
    late = create(client(world()), as_of="2026-12-01").json()["content"]
    assert "no source confirms that sign-off happened" in texts(late, "uncertain")
    early = create(client(world()), as_of="2026-11-16").json()["content"]
    assert "sign-off happened" not in texts(early, "uncertain")

def test_blocked_and_overdue_issues_always_get_a_next_action():
    c = create(client(world(writer=FakeWriter(actions=[("Resolve ALPHA-103 with Chi.", ["F8"])])))).json()["content"]
    for key in ("ALPHA-102", "ALPHA-103", "ALPHA-105", "ALPHA-107"):
        assert key in texts(c, "next_actions")

# --- model sentences are checked against the facts they cite ---

FACT = {"text": "ALPHA-103 is blocked: Awaiting API contract (owner Chi; overdue since 2026-11-17).", "sources": ["JIRA:ALPHA-103"]}

@pytest.mark.parametrize("text,reason", [
    ("Chi must unblock ALPHA-103, late since 2026-11-17.", None),
    ("Chi must unblock BETA-103.", "issue key"),
    ("ALPHA-103 will be fixed by 2026-12-05.", "date"),
    ("ALPHA-103 is 14 days late.", "number"),
    ("Binh must unblock ALPHA-103.", "owner"),
])
def test_unsupported_sentence_is_rejected(text, reason):
    got = unsupported(text, [FACT], 1, {"Chi", "Binh"})
    assert got is None if reason is None else reason in got

def test_sentence_without_valid_fact_id_is_rejected():
    assert "fact id" in unsupported("All good.", [], 0, set())
    assert "fact id" in unsupported("All good.", [FACT], 2, set())

def test_invented_sentence_is_dropped_and_logged_in_the_run():
    w = world(writer=FakeWriter(summary=[("2 of 10 issues are Done.", ["F1"]), ("BETA-101 slipped to 2027-01-01.", ["F1"])]))
    body = create(client(w)).json()
    assert [i["text"] for i in body["content"]["summary"]] == ["2 of 10 issues are Done."]
    step = next(s for s in body["run"]["steps"] if s["step"] == "write_text")
    assert step["rejected_sentences"] == [
        {"text": "BETA-101 slipped to 2027-01-01.", "reason": "issue key not in cited facts"}]

@pytest.mark.parametrize("raw,clean", [
    ("2 of 10 issues are Done (F1).", "2 of 10 issues are Done."),
    ("2 of 10 issues are Done [F1, F1].", "2 of 10 issues are Done."),
    ("2 of 10 issues are Done (F1; sprint 12).", "2 of 10 issues are Done (sprint 12)."),
])
def test_fact_ids_copied_into_the_sentence_are_removed(raw, clean):
    w = world(writer=FakeWriter(summary=[(raw, ["F1"])]))
    assert create(client(w)).json()["content"]["summary"][0]["text"] == clean

def test_check_sources_rejects_missing_and_foreign_sources():
    b = ContentBuilder("ALPHA", 12, date(2026, 12, 1))
    b.add("risks", "Something bad.", [])
    with pytest.raises(UnsourcedContent):
        b.build()
    with pytest.raises(UnsourcedContent):
        check_sources({"project_key": "ALPHA", **{s: [] for s in SECTIONS}, "sources": [{"id": "x", "project_id": "BETA"}]})

# --- access ---

@pytest.mark.parametrize("headers,code", [
    ({}, 401),
    ({"X-Allowed-Project": "ALPHA", "X-User-Id": "pm-alpha"}, 401),
    ({"Authorization": "Bearer not-a-token"}, 401),
    (auth("pm-beta"), 403),
])
def test_refused_request_reaches_no_upstream(headers, code):
    w = world()
    assert create(client(w), headers=headers).status_code == code
    assert w.embedder.calls == 0 and w.answerer.calls == 0 and w.writer.calls == [] and w.store.runs == []

def test_unknown_project_and_empty_sprint_are_denied_or_404():
    w = world()
    c = client(w)
    assert create(c, project="OMEGA", headers=auth("pm-alpha")).status_code == 403
    r = create(c, sprint=99)
    assert r.status_code == 404 and r.json()["detail"]["report_created"] is False

# --- injected failures: stop, record the run, create nothing, send nothing ---

def flaky(times, error=None):
    fc = FlakyJiraClient(error or httpx.ReadTimeout("slow"), times)
    return fc, lambda allowed: JiraTools(allowed_project=allowed, client=fc)

def test_jira_timeout_is_retried_once_then_succeeds():
    fc, factory = flaky(1)
    r = create(client(world(jira=factory)))
    assert r.status_code == 201 and fc.calls == 2

@pytest.mark.parametrize("fault,code,step", [
    ({"jira": flaky(9)[1]}, 504, "collect_sprint"),
    ({"jira": flaky(9, httpx.ConnectError("down"))[1]}, 502, "collect_sprint"),
    ({"writer": FakeWriter(error=UpstreamTimeoutError("SECRET-DETAIL"))}, 504, "write_text"),
    ({"writer": FakeWriter(error=UpstreamRateLimitError("x"))}, 429, "write_text"),
    ({"writer": FakeWriter(error=InvalidModelOutputError("x"))}, 502, "write_text"),
    ({"writer": FakeWriter(summary=[("BETA-101 is late.", ["F1"])])}, 502, "write_text"),
    ({"answerer": FakeAnswerer(error=UpstreamTimeoutError("x"))}, 504, "collect_documents"),
    ({"vectors": FakeVectorStore(error=psycopg.OperationalError("x"))}, 503, "collect_documents"),
])
def test_failed_step_creates_no_report(fault, code, step):
    w = world(**fault)
    r = create(client(w))
    assert r.status_code == code
    d = r.json()["detail"]
    assert d["failed_step"] == step and d["report_created"] is False
    assert w.store.count_reports() == 0 and w.channel.delivered == []
    assert w.store.runs[-1]["status"] == "failed" and w.store.runs[-1]["failed_step"] == step
    assert "SECRET-DETAIL" not in r.text

def test_time_budget_stops_the_run():
    w = world()
    flow = WeeklyReportWorkflow(w.search, w.answerer, w.writer, w.jira, w.store, budget_sec=-1)
    with pytest.raises(WorkflowFailed) as e:
        flow.run("ALPHA", 12, date(2026, 12, 1), "ALPHA", "pm-alpha")
    assert e.value.status_code == 504 and w.store.count_reports() == 0

# --- LLM client mapping ---

REQ = httpx.Request("POST", "http://x")

@pytest.mark.parametrize("error,expected", [
    (APITimeoutError(REQ), UpstreamTimeoutError),
    (RateLimitError("x", response=httpx.Response(429, request=REQ), body=None), UpstreamRateLimitError),
])
def test_writer_maps_upstream_errors(error, expected):
    def parse(**_): raise error
    with pytest.raises(expected):
        ReportWriter(SimpleNamespace(responses=SimpleNamespace(parse=parse)), "m").write([])

def test_writer_rejects_malformed_output_and_offers_no_tools():
    seen = {}
    def parse(**kw):
        seen.update(kw)
        return SimpleNamespace(output_parsed=None, output_text="{not json")
    with pytest.raises(InvalidModelOutputError):
        ReportWriter(SimpleNamespace(responses=SimpleNamespace(parse=parse)), "m").write([])
    assert "tools" not in seen and seen["text_format"] is DraftText
