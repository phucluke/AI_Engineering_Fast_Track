"""Weekly report content: facts built in Python, each with a source (Week 6 / F03).

Python writes progress, completed, blockers, risks and uncertain items from Jira
records and verified document quotes. The model adds only a summary and next actions,
and every sentence it writes is checked here against the facts it cites.
"""
from __future__ import annotations
from collections import Counter
from datetime import date
from typing import Any
import re
from app.services.rag_answer import AnswerResult
from app.services.sprint_health import SprintHealth

SECTIONS = ("summary", "progress", "completed", "blockers", "risks", "next_actions", "uncertain")
TITLES = {"summary": "Summary", "progress": "Progress", "completed": "Completed", "blockers": "Blockers",
          "risks": "Risks", "next_actions": "Next actions", "uncertain": "Unconfirmed facts"}
# key -> question sent to the W4 grounded answerer
DOC_QUESTIONS = {
    "uat": "What is the UAT sign-off date?",
    "release": "What is the planned release date?",
    "risk": "What is the main delivery risk?",
}
DOC_LABELS = {"uat": "UAT sign-off date", "release": "Planned release date", "risk": "Main delivery risk"}
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
KEY = re.compile(r"\b[A-Z]+-\d+\b")
NUMBER = re.compile(r"\d+")
FACT_REF = re.compile(r"([(\[])\s*(?:F\d+\s*[,;:]?\s*)+")  # "(F2, F9)" or "(F9; owner Chi)"
EMPTY_BRACKETS = re.compile(r"\s*(?:\(\s*\)|\[\s*\])")

class UnsourcedContent(Exception):
    """A report item has no source, or a source from another project."""

class ContentBuilder:
    def __init__(self, project_key: str, sprint_id: int, as_of: date):
        self.project_key, self.sprint_id, self.as_of = project_key, sprint_id, as_of
        self.sections: dict[str, list[dict[str, Any]]] = {s: [] for s in SECTIONS}
        self.sources: dict[str, dict[str, Any]] = {}
        self._n = 0

    def add(self, section: str, text: str, sources: list[str], origin: str = "python") -> None:
        self._n += 1
        self.sections[section].append({"id": f"F{self._n}", "text": text, "sources": sources, "origin": origin})

    def _source(self, sid: str, **data: Any) -> str:
        self.sources.setdefault(sid, {"id": sid, "project_id": self.project_key, **data})
        return sid

    def add_jira(self, issues: list[dict[str, Any]], health: SprintHealth) -> None:
        for i in issues:
            self._source(f"JIRA:{i['issue_key']}", type="jira", **{
                k: i.get(k) for k in ("issue_key", "status", "assignee", "due_date", "blocker", "summary")})
        sprint = self._source(f"JIRA:{self.project_key}/sprint/{self.sprint_id}", type="jira_sprint",
                              issue_keys=[i["issue_key"] for i in issues])
        done = [i for i in issues if i["status"] == "Done"]
        self.open_count, self.total = len(issues) - len(done), len(issues)
        self.add("progress", f"Sprint {self.sprint_id}: {len(done)} of {len(issues)} issues are Done "
                 f"({100 * len(done) // len(issues)}%).", [sprint])
        for status, n in sorted(Counter(i["status"] for i in issues).items()):
            if status == "Done":
                continue
            keys = [i["issue_key"] for i in issues if i["status"] == status]
            self.add("progress", f"{status}: {n} ({', '.join(keys)}).", [f"JIRA:{k}" for k in keys])
        for i in done:
            self.add("completed", f"{i['issue_key']} is Done: {i['summary']} (owner {i.get('assignee') or 'not set'}).",
                     [f"JIRA:{i['issue_key']}"])
        if done:
            self.add("uncertain", "Jira records have no completion date. The Completed section lists every sprint issue "
                     "with status Done, not only issues finished this week.", [sprint])
        for b in health.blocked:
            late = f"; overdue since {b.due_date}" if b.reason == "overdue+blocked" else ""
            self.add("blockers", f"{b.issue_key} is blocked: {b.blocker or 'no reason recorded'} "
                     f"(owner {b.assignee or 'not set'}{late}).", [f"JIRA:{b.issue_key}"])
        if health.blocked:
            keys = [b.issue_key for b in health.blocked]
            self.add("uncertain", f"No source gives an expected unblock date for {', '.join(keys)}.",
                     [f"JIRA:{k}" for k in keys])
        for o in health.overdue:
            if o.reason == "overdue":  # blocked issues are already listed under blockers
                self.add("risks", f"{o.issue_key} is overdue: due {o.due_date}, status {o.status}, "
                         f"owner {o.assignee or 'not set'}.", [f"JIRA:{o.issue_key}"])
        self._sprint_source = sprint

    def add_document(self, key: str, result: AnswerResult) -> None:
        """Use only verified verbatim quotes, never the model's paraphrase."""
        label = DOC_LABELS[key]
        cites = [c for c in result.citations if c.project_id == self.project_key]
        if result.status == "no_evidence" or not cites:
            sid = self._source(f"SEARCH:{key}", type="search", query=DOC_QUESTIONS[key], result="no evidence")
            self.add("uncertain", f"{label}: not found in the project documents.", [sid])
            return
        sids = [self._source(f"DOC:{c.doc_id}#{c.chunk_index}", type="document", doc_id=c.doc_id, title=c.title,
                             path=c.path, char_start=c.char_start, char_end=c.char_end, quotes={}) for c in cites]
        for sid, c in zip(sids, cites):
            self.sources[sid]["quotes"][key] = c.quote
        dates = sorted({d for c in cites for d in ISO_DATE.findall(c.quote)})
        if result.status == "conflict" or (key != "risk" and len(dates) > 1):
            quotes = "; ".join(f"{c.doc_id} says \"{c.quote}\"" for c in cites)
            self.add("uncertain", f"{label}: documents disagree. {quotes}", sids)
            return
        if key == "risk":
            self.add("risks", f"{label} in the documents: \"{cites[0].quote}\"", sids)
            return
        if not dates:
            self.add("uncertain", f"{label}: the documents mention it without a usable date.", sids)
            return
        when, days = dates[0], (date.fromisoformat(dates[0]) - self.as_of).days
        rel = f"in {days} days" if days > 0 else ("today" if days == 0 else f"{-days} days ago")
        if key == "uat":
            self.add("progress", f"{label} is {when} ({rel}).", sids)
            if days <= 0:
                self.add("uncertain", f"{label} {when} has been reached, but no source confirms that sign-off happened.", sids)
        elif self.open_count:
            self.add("risks", f"{label} is {when} ({rel}) and {self.open_count} of {self.total} sprint issues are not Done.",
                     [*sids, self._sprint_source])
        else:
            self.add("progress", f"{label} is {when} ({rel}).", sids)

    def facts(self) -> list[dict[str, Any]]:
        return [{"id": i["id"], "section": s, "text": i["text"]}
                for s in SECTIONS for i in self.sections[s] if i["origin"] == "python"]

    def add_model_text(self, section: str, lines: list[Any]) -> list[dict[str, str]]:
        """Keep a model sentence only if the facts it cites support it. Returns the rejected ones with a reason."""
        by_id = {i["id"]: i for s in SECTIONS for i in self.sections[s] if i["origin"] == "python"}
        names = {str(s["assignee"]) for s in self.sources.values() if s.get("assignee")}
        rejected = []
        for line in lines:
            text = EMPTY_BRACKETS.sub("", FACT_REF.sub(r"\1", line.text)).strip()  # ids belong in fact_ids, not in the sentence
            reason = unsupported(text, [by_id[f] for f in line.fact_ids if f in by_id],
                                 len(line.fact_ids), names)
            if reason:
                rejected.append({"text": text, "reason": reason})
                continue
            sids = list(dict.fromkeys(s for f in line.fact_ids for s in by_id[f]["sources"]))
            self.add(section, text, sids, origin="model")
        return rejected

    def fill_next_actions(self, health: SprintHealth) -> None:
        """Every blocked or overdue issue gets a next action, even if the model skipped it."""
        covered = set(KEY.findall(" ".join(i["text"] for i in self.sections["next_actions"])))
        for row in {r.issue_key: r for r in [*health.blocked, *health.overdue]}.values():
            if row.issue_key not in covered:
                what = f"resolve the blocker \"{row.blocker}\"" if row.blocker else "agree on a new due date"
                self.add("next_actions", f"Follow up with {row.assignee or 'the PM (no owner set)'} on {row.issue_key}: {what}.",
                         [f"JIRA:{row.issue_key}"])

    def build(self) -> dict[str, Any]:
        used = {s for sec in self.sections.values() for i in sec for s in i["sources"]}
        content = {"project_key": self.project_key, "sprint_id": self.sprint_id, "as_of": self.as_of.isoformat(),
                   **self.sections, "sources": [v for k, v in self.sources.items() if k in used]}
        check_sources(content)
        return content

def unsupported(text: str, cited: list[dict[str, Any]], n_claimed: int, names: set[str]) -> str | None:
    """Return why a model sentence is not supported by its cited facts, or None.

    Checks issue keys, dates, numbers and owner names. It does not judge wording,
    which is one reason a PM still reviews the draft.
    """
    if not text.strip():
        return "empty sentence"
    if not cited or len(cited) != n_claimed:
        return "missing or unknown fact id"
    allowed = " ".join([c["text"] for c in cited] + [s for c in cited for s in c["sources"]])
    if set(KEY.findall(text)) - set(KEY.findall(allowed)):
        return "issue key not in cited facts"
    if set(ISO_DATE.findall(text)) - set(ISO_DATE.findall(allowed)):
        return "date not in cited facts"
    strip = lambda s: KEY.sub(" ", ISO_DATE.sub(" ", s))
    if set(NUMBER.findall(strip(text))) - set(NUMBER.findall(strip(allowed))):
        return "number not in cited facts"
    for name in names:
        pat = rf"\b{re.escape(name)}\b"
        if re.search(pat, text) and not re.search(pat, allowed):
            return "owner not in cited facts"
    return None

def check_sources(content: dict[str, Any]) -> None:
    """Every item needs a known source, and every source must belong to the report's project."""
    known = {s["id"]: s for s in content["sources"]}
    for section in SECTIONS:
        for item in content[section]:
            if not item["sources"] or any(s not in known for s in item["sources"]):
                raise UnsourcedContent(f"{section} item {item['id']} has no valid source")
    if any(s["project_id"] != content["project_key"] for s in content["sources"]):
        raise UnsourcedContent("source belongs to another project")

def apply_edit(content: dict[str, Any], edits: dict[str, list[str]], editor: str, version: int) -> dict[str, Any]:
    """Return new content. Unchanged lines keep their sources; new or changed lines are attributed to the editor.

    A changed line must not keep its Jira or document source, because that source no longer backs the text.
    """
    out = {**content, "sources": list(content["sources"])}
    human = f"HUMAN:{editor}@v{version}"
    n = 0
    for section, lines in edits.items():
        existing = {i["text"]: i for i in content[section]}
        items = []
        for text in lines:
            text = text.strip()
            if text in existing:
                items.append(existing[text])
                continue
            n += 1
            items.append({"id": f"H{version}.{n}", "text": text, "sources": [human], "origin": "human"})
        out[section] = items
    if n:
        out["sources"].append({"id": human, "project_id": content["project_key"], "type": "human", "editor": editor})
    used = {s for sec in SECTIONS for i in out[sec] for s in i["sources"]}
    out["sources"] = [s for s in out["sources"] if s["id"] in used]
    check_sources(out)
    return out

def render_markdown(content: dict[str, Any]) -> str:
    lines = [f"# Weekly report: {content['project_key']}, sprint {content['sprint_id']}", "", f"As of {content['as_of']}"]
    for section in SECTIONS:
        lines += ["", f"## {TITLES[section]}", ""]
        lines += [f"- {i['text']} [{', '.join(i['sources'])}]" for i in content[section]] or ["- None."]
    lines += ["", "## Sources", ""]
    for s in content["sources"]:
        if s["type"] == "document":
            quotes = "; ".join(f"\"{q}\"" for q in s["quotes"].values())
            desc = f"{s['title']}, {s['path']} (chars {s['char_start']}-{s['char_end']}): {quotes}"
        elif s["type"] == "jira":
            desc = f"status {s['status']}, owner {s['assignee']}, due {s['due_date']}"
        elif s["type"] == "jira_sprint":
            desc = f"{len(s['issue_keys'])} issues"
        elif s["type"] == "human":
            desc = f"edited by {s['editor']}"
        else:
            desc = f"search \"{s['query']}\": {s['result']}"
        lines.append(f"- {s['id']}: {desc}")
    return "\n".join(lines) + "\n"
