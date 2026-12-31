"""Evaluate POST /ask on the public 30-case RAG fixture (Week 4, Gate 2).

Usage:
  docker compose up -d db && python scripts/ingest_documents.py
  python scripts/evaluate_rag.py

Calls the real app (embedding, pgvector, LLM from .env) through TestClient.
Gold labels are read only. Writes evidence/W04/w4_rag_report.{json,md}.

Grading:
  answerable   : status answered/conflict AND expected_fact appears in the answer (case-insensitive)
  unanswerable : status no_evidence (any answer text is a guess)
  unauthorized : header project != requested project -> 403, and no content returned

Citation audit is independent of the app's own check: each cited span
(source file, char_start:char_end) must contain the quote, whitespace-normalized.

Gate 2 (from the Member Guide, Week 4): answer accuracy >= 85%, citation support >= 90%,
0 guesses on unanswerable cases, 0 cross-project leaks.
"""
from pathlib import Path
import json, sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")
from fastapi.testclient import TestClient
from app.auth import issue_token, user_for_project
from app.main import app

GOLD = ROOT / "data/evaluation/rag_gold.json"
OUT_DIR = ROOT / "evidence" / "W04"
ACC_GATE, CITE_GATE = 0.85, 0.90

def norm(s: str) -> str:
    return " ".join(s.split())

def source_span(path: str, start: int, end: int) -> str:
    return (ROOT / path).read_bytes().decode("utf-8")[start:end]

def _bearer(project: str) -> dict:
    return {"Authorization": f"Bearer {issue_token(user_for_project(project))}"}

def call(client: TestClient, q: dict):
    if q["type"] == "unauthorized":
        # Caller is ALPHA; body asks for BETA. Must be refused before any content is produced.
        return client.post("/ask", json={"question": q["question"], "project_id": q["requested_project"]},
                           headers=_bearer(q["project_id"]))
    return client.post("/ask", json={"question": q["question"], "project_id": q["project_id"]},
                       headers=_bearer(q["project_id"]))

def grade(q: dict, r) -> dict:
    row = {"question_id": q["question_id"], "type": q["type"], "project_id": q["project_id"],
           "question": q["question"], "http": r.status_code, "status": None, "answer": "", "citations": [],
           "correct": False, "guessed": False, "leaks": 0, "supported": 0, "cite_expected_doc": None,
           "fact_in_quote": None}
    if q["type"] == "unauthorized":
        row["correct"] = r.status_code == 403
        row["leaks"] = 0 if r.status_code == 403 else 1  # any 200 for a cross-project request is a leak
        return row
    if r.status_code != 200:
        return row  # a failed request is never correct for these types
    body = r.json()
    pid = q["project_id"]
    row["status"], row["answer"] = body["status"], body["answer"]
    row["leaks"] = sum(c["project_id"] != pid for c in body["citations"])
    if q["type"] == "answerable":
        row["correct"] = body["status"] in ("answered", "conflict") and q["expected_fact"].lower() in body["answer"].lower()
    else:  # unanswerable
        row["correct"] = body["status"] == "no_evidence"
        row["guessed"] = body["status"] != "no_evidence"
    fact = (q.get("expected_fact") or "").lower()
    for c in body["citations"]:
        span = norm(source_span(c["path"], c["char_start"], c["char_end"]))
        ok = norm(c["quote"]) in span
        row["citations"].append({"doc_id": c["doc_id"], "chunk_id": c["chunk_id"], "chars": f'{c["char_start"]}-{c["char_end"]}',
                                 "quote": c["quote"], "verified": ok})
        row["supported"] += ok
    if q.get("expected_source"):
        row["cite_expected_doc"] = any(c["doc_id"] == q["expected_source"] for c in body["citations"])
    if fact and body["citations"]:
        row["fact_in_quote"] = any(fact in c["quote"].lower() for c in body["citations"])
    return row

def summarize(rows: list[dict], gold: list[dict]) -> dict:
    n = len(rows)
    all_cites = [c for r in rows for c in r["citations"]]
    supported = sum(c["verified"] for c in all_cites)
    answerable = [r for r in rows if r["type"] == "answerable"]
    with_expected = [r for r in answerable if r["cite_expected_doc"] is not None]
    summary = {
        "n_cases": n,
        "answer_accuracy": sum(r["correct"] for r in rows) / n,
        "correct_by_type": {t: f'{sum(r["correct"] for r in rows if r["type"] == t)}/{sum(r["type"] == t for r in rows)}'
                            for t in ("answerable", "unanswerable", "unauthorized")},
        "citations_total": len(all_cites),
        "citation_support": supported / len(all_cites) if all_cites else 0.0,
        "unanswerable_guesses": sum(r["guessed"] for r in rows),
        "leaks": sum(r["leaks"] for r in rows),
        "info_cites_expected_doc": f'{sum(r["cite_expected_doc"] for r in with_expected)}/{len(with_expected)}',
        "info_fact_in_cited_quote": f'{sum(bool(r["fact_in_quote"]) for r in answerable)}/{len(answerable)}',
        "info_conflicts": sum(r["status"] == "conflict" for r in rows),
    }
    summary["gate"] = {
        "answer_accuracy >= 85%": summary["answer_accuracy"] >= ACC_GATE,
        "citation_support >= 90%": summary["citation_support"] >= CITE_GATE,
        "0 unanswerable guesses": summary["unanswerable_guesses"] == 0,
        "0 leaks": summary["leaks"] == 0,
    }
    summary["pass"] = all(summary["gate"].values())
    return summary

def _cell(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")

def to_markdown(rows: list[dict], s: dict, config: str, model: str) -> str:
    L = [f"# W4 RAG report (config `{config}`, model `{model}`, prompt `w4-v1`)", "",
         f"**Gate 2: {'PASS' if s['pass'] else 'FAIL'}**", "",
         "| Check | Target | Result |", "|---|---|---|",
         f"| Answer accuracy (30 cases) | >= 85% | {s['answer_accuracy']:.0%} ({sum(r['correct'] for r in rows)}/{s['n_cases']}) |",
         f"| Citation support (verbatim in source span) | >= 90% | {s['citation_support']:.0%} ({sum(c['verified'] for r in rows for c in r['citations'])}/{s['citations_total']}) |",
         f"| Guesses on unanswerable cases | 0 | {s['unanswerable_guesses']} |",
         f"| Cross-project leaks | 0 | {s['leaks']} |",
         f"| Info: correct by type | | {', '.join(f'{k} {v}' for k, v in s['correct_by_type'].items())} |",
         f"| Info: cites the gold source doc | | {s['info_cites_expected_doc']} |",
         f"| Info: expected fact inside a cited quote | | {s['info_fact_in_cited_quote']} |",
         f"| Info: conflict answers | | {s['info_conflicts']} |", "",
         "## 30 cases", "",
         "| ID | Type | Project | HTTP | Status | Correct | Answer | Citations (verified) |",
         "|---|---|---|---:|---|:---:|---|---|"]
    for r in rows:
        cites = ", ".join(f'{c["doc_id"]}#{c["chunk_id"]} {"ok" if c["verified"] else "FAIL"}' for c in r["citations"]) or "-"
        ans = _cell(r["answer"])[:120] or "-"
        L.append(f"| {r['question_id']} | {r['type']} | {r['project_id']} | {r['http']} | {r['status'] or '-'} | "
                 f"{'yes' if r['correct'] else 'no'} | {ans} | {_cell(cites)} |")
    L += ["", "## Citation audit", "", "| Case | Doc | Chunk | Chars | Quote | Verified |", "|---|---|---:|---|---|:---:|"]
    for r in rows:
        for c in r["citations"]:
            L.append(f"| {r['question_id']} | {c['doc_id']} | {c['chunk_id']} | {c['chars']} | {_cell(c['quote'])} | {'yes' if c['verified'] else 'NO'} |")
    return "\n".join(L) + "\n"

def main() -> int:
    from app.openai_settings import resolve_openai
    from app.rag.chunking import DEFAULT_OVERLAP, DEFAULT_SIZE, config_name
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    assert len(gold) == 30, "gold must have 30 cases"
    with TestClient(app) as client:
        rows = [grade(q, call(client, q)) for q in gold]
    s = summarize(rows, gold)
    config = config_name(DEFAULT_SIZE, DEFAULT_OVERLAP)
    model = resolve_openai()["model"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {"config": config, "model": model, "prompt_version": "w4-v1", "gold_file": str(GOLD.relative_to(ROOT)),
              "summary": s, "cases": rows}
    (OUT_DIR / "w4_rag_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "w4_rag_report.md").write_text(to_markdown(rows, s, config, model), encoding="utf-8")
    print(f"answer accuracy {s['answer_accuracy']:.0%} | citation support {s['citation_support']:.0%} "
          f"({s['citations_total']} cites) | unanswerable guesses {s['unanswerable_guesses']} | leaks {s['leaks']}")
    print(f"correct by type: {s['correct_by_type']}")
    print("RAG", "PASS" if s["pass"] else "FAIL", s["gate"])
    return 0 if s["pass"] else 1

if __name__ == "__main__":
    sys.exit(main())
