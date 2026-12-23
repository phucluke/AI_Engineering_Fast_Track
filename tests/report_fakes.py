"""Fakes for the Week 6 tests: in-memory store, answerer, writer, channel, Jira. No network, no DB."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
from app.routes.search import SearchService
from app.services.jira_tools import JiraTools
from app.services.rag_answer import AnswerResult, VerifiedCitation
from app.services.report_store import ReportNotFound
from app.services.report_writer import DraftLine, DraftText

QUOTES = {"UAT": "UAT sign-off date: 2026-11-20.", "release": "Planned release: 2026-12-03.",
          "risk": "The main delivery risk is external identity service availability."}

def cite(doc="PM-03", project="ALPHA", quote=QUOTES["UAT"], idx=0):
    return VerifiedCitation(chunk_id=1, doc_id=doc, project_id=project, title="Alpha – Sprint goals",
                            path="data/documents/PM-03_alpha_sprint_goals.txt", chunk_index=idx,
                            char_start=0, char_end=465, quote=quote)

class FakeEmbedder:
    def __init__(self): self.calls = 0
    def embed(self, texts):
        self.calls += 1
        return [[0.1] * 1536 for _ in texts]

class FakeVectorStore:
    def __init__(self, error=None): self.error = error
    def search(self, project_id, config, qvec, k):
        if self.error: raise self.error
        return []

class FakeAnswerer:
    """Answers the three document questions. overrides: {"UAT": AnswerResult}."""
    def __init__(self, overrides=None, error=None):
        self.overrides, self.error, self.calls = overrides or {}, error, 0
    def answer(self, question, hits):
        self.calls += 1
        if self.error: raise self.error
        key = next(k for k in QUOTES if k in question)
        return self.overrides.get(key) or AnswerResult("answered", "x", [cite(quote=QUOTES[key])])

class FakeWriter:
    def __init__(self, summary=None, actions=None, error=None):
        self.summary = [("Sprint 12 has 2 of 10 issues Done.", ["F1"])] if summary is None else summary
        self.actions, self.error, self.calls = actions or [], error, []
    def write(self, facts):
        self.calls.append(facts)
        if self.error: raise self.error
        lines = lambda rows: [DraftLine(text=t, fact_ids=f) for t, f in rows]
        return DraftText(summary=lines(self.summary), next_actions=lines(self.actions))

class FakeChannel:
    def __init__(self, error=None): self.error, self.delivered = error, []
    def deliver(self, report_id, body):
        if self.error: raise self.error
        self.delivered.append((report_id, body))
        return f"MSG-{len(self.delivered)}-{report_id}"

class FlakyJiraClient:
    """Raises on the first n GET calls, then uses the real mock Jira."""
    def __init__(self, error, times):
        self.real, self.error, self.times, self.calls = JiraTools("X").client, error, times, 0
    def get(self, url, headers=None):
        self.calls += 1
        if self.calls <= self.times: raise self.error
        return self.real.get(url, headers=headers)
    def close(self): self.real.close()

class MemoryTx:
    def __init__(self, store, report): self.store, self.report, self.rows, self.box = store, report, [], []
    def update(self, **fields): self.report.update(fields)
    def audit(self, action, actor, from_status, to_status, detail=None):
        self.rows.append({"action": action, "actor": actor, "from_status": from_status, "to_status": to_status,
                          "version": self.report["version"], "detail": detail, "at": datetime.now(timezone.utc)})
    def record_sent(self, message_id, body, actor):
        self.box.append({"message_id": message_id, "body": body, "sent_by": actor, "version": self.report["version"]})
        self.report["sent_at"] = datetime.now(timezone.utc)

class MemoryReportStore:
    """Same contract as PgReportStore: changes are visible only if the tx block succeeds."""
    def __init__(self): self.reports, self.audits, self.boxes, self.runs = {}, {}, {}, []
    def create(self, report, run):
        rid = report["report_id"]
        self.reports[rid] = {**deepcopy(report), "status": "draft", "version": 1, "reviewer_id": None,
                             "approved_version": None, "approved_hash": None, "sent_at": None}
        self.audits[rid] = [{"action": "create", "actor": report["created_by"], "from_status": None, "to_status": "draft",
                             "version": 1, "detail": f"run {run['run_id']}", "at": datetime.now(timezone.utc)}]
        self.runs.append(deepcopy(run))
    def save_failed_run(self, run): self.runs.append(deepcopy(run))
    def get(self, report_id):
        if report_id not in self.reports: raise ReportNotFound(report_id)
        return deepcopy(self.reports[report_id])
    @contextmanager
    def tx(self, report_id):
        t = MemoryTx(self, self.get(report_id))
        yield t
        self.reports[report_id] = t.report
        self.audits[report_id] += t.rows
        self.boxes.setdefault(report_id, []).extend(t.box)
    def audit_log(self, report_id): return list(self.audits[report_id])
    def outbox(self, report_id): return list(self.boxes.get(report_id, []))
    def count_reports(self): return len(self.reports)

def world(**kw):
    """Everything the API needs, with one place to inject a fault."""
    w = SimpleNamespace(store=MemoryReportStore(), answerer=FakeAnswerer(), writer=FakeWriter(), channel=FakeChannel(),
                        embedder=FakeEmbedder(), vectors=FakeVectorStore(),
                        jira=lambda allowed: JiraTools(allowed_project=allowed))
    for k, v in kw.items(): setattr(w, k, v)
    w.search = SearchService(w.embedder, w.vectors, "w400o60")
    return w
