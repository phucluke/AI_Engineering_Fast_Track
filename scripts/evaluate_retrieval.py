"""Evaluate retrieval on the public 20-query fixture (Week 3).

Usage:
  python scripts/evaluate_retrieval.py                               # config w400o60
  python scripts/evaluate_retrieval.py --configs w400o60 w40o10      # chunk-size ablation

Metrics (doc-level unless noted):
  recall@k      : a relevant doc (retrieval_gold.json relevant_doc_ids) is in top-k
  fact@5        : a top-5 chunk of the same project contains expected_fact (text match)
  mrr           : 1 / rank of first relevant doc within top-5
  leak          : returned chunks whose project differs from the query project (must be 0)
  postfilter@5  : baseline. Unfiltered top-5 across all projects, then keep the query project.
                  Reported twice: question naming the project, and question with the name removed
                  (the nameless version is the fair comparison, since names help retrieval).

Gold labels are read only. Writes evidence/W03/w3_retrieval_report.{json,md}.
"""
from pathlib import Path
import argparse, json, re, sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")
from app.rag.embeddings import OpenAIEmbedder
from app.rag.store import VectorStore

GOLD = ROOT / "data/evaluation/retrieval_gold.json"
NAME_RE = re.compile(r"Project (Alpha|Beta|Gamma)", re.IGNORECASE)  # used for the nameless baseline only
OUT_DIR = ROOT / "evidence" / "W03"
KS = (1, 3, 5)

def evaluate_config(store, config: str, gold: list[dict], qvecs: list[list[float]], nameless_qvecs: list[list[float]]) -> dict:
    per_query, leaks = [], 0
    rec = {k: 0 for k in KS}
    fact_hits = mrr_sum = post_hits = nameless_post_hits = 0
    post_returned = nameless_post_returned = 0
    for q, qv, nqv in zip(gold, qvecs, nameless_qvecs):
        pid, rel = q["project_id"], set(q["relevant_doc_ids"])
        rows = store.search(pid, config, qv, 5)
        leaks += sum(r["project_id"] != pid for r in rows)
        docs = []  # distinct doc ids in rank order
        for r in rows:
            if r["doc_id"] not in docs:
                docs.append(r["doc_id"])
        for k in KS:
            if rel & set(docs[:k]):
                rec[k] += 1
        first = next((i + 1 for i, d in enumerate(docs) if d in rel), None)
        if first:
            mrr_sum += 1 / first
        fact = q["expected_fact"].lower()
        fact_ok = any(fact in r["text"].lower() for r in rows)
        fact_hits += fact_ok
        # Post-filter baseline: top-5 over the whole index, then keep this project.
        base = [r for r in store.search(None, config, qv, 5) if r["project_id"] == pid]
        post_returned += len(base)
        post_hits += any(r["doc_id"] in rel for r in base)
        # Same baseline, but the question no longer names the project (harder, closer to real use).
        nbase = [r for r in store.search(None, config, nqv, 5) if r["project_id"] == pid]
        nameless_post_returned += len(nbase)
        nameless_post_hits += any(r["doc_id"] in rel for r in nbase)
        per_query.append({
            "query_id": q["query_id"], "project_id": pid, "question": q["question"],
            "relevant_doc_ids": sorted(rel), "top_docs": docs, "first_relevant_rank": first,
            "fact_in_top5": fact_ok, "returned_chunks": len(rows),
            "postfilter_returned_chunks": len(base), "postfilter_nameless_returned_chunks": len(nbase),
        })
    n = len(gold)
    return {
        "config": config, "n_queries": n,
        "recall_at_1": rec[1] / n, "recall_at_3": rec[3] / n, "recall_at_5": rec[5] / n,
        "fact_at_5": fact_hits / n, "mrr_at_5": mrr_sum / n,
        "leaked_chunks": leaks,
        "postfilter_recall_at_5": post_hits / n,
        "postfilter_avg_returned_chunks": post_returned / n,
        "postfilter_nameless_recall_at_5": nameless_post_hits / n,
        "postfilter_nameless_avg_returned_chunks": nameless_post_returned / n,
        "prefilter_avg_returned_chunks": sum(p["returned_chunks"] for p in per_query) / n,
        "misses_at_5": [p["query_id"] for p in per_query if p["first_relevant_rank"] is None or p["first_relevant_rank"] > 5],
        "per_query": per_query,
    }

def to_markdown(results: list[dict], embedding_model: str) -> str:
    lines = [f"# W3 retrieval report (embedding model: `{embedding_model}`)", "",
             "| config | Recall@1 | Recall@3 | Recall@5 | fact@5 | MRR@5 | leaked chunks | pre-filter avg chunks | post-filter Recall@5 (question names project) | post-filter Recall@5 (no project name) | post-filter avg chunks (no name) |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in results:
        lines.append(f"| {r['config']} | {r['recall_at_1']:.0%} | {r['recall_at_3']:.0%} | {r['recall_at_5']:.0%} | "
                     f"{r['fact_at_5']:.0%} | {r['mrr_at_5']:.2f} | {r['leaked_chunks']} | "
                     f"{r['prefilter_avg_returned_chunks']:.2f} | {r['postfilter_recall_at_5']:.0%} | "
                     f"{r['postfilter_nameless_recall_at_5']:.0%} | {r['postfilter_nameless_avg_returned_chunks']:.2f} |")
    for r in results:
        lines += ["", f"## {r['config']} misses@5: {', '.join(r['misses_at_5']) or 'none'}"]
    return "\n".join(lines) + "\n"

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", nargs="+", default=["w400o60"])
    args = ap.parse_args()
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    assert len(gold) == 20, "gold must have 20 queries"
    store, embedder = VectorStore(), OpenAIEmbedder()
    qvecs = embedder.embed([q["question"] for q in gold])
    nameless = [NAME_RE.sub("this project", q["question"]) for q in gold]
    nameless_qvecs = embedder.embed(nameless)
    results = [evaluate_config(store, c, gold, qvecs, nameless_qvecs) for c in args.configs]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {"embedding_model": embedder.model, "gold_file": str(GOLD.relative_to(ROOT)), "results": results}
    (OUT_DIR / "w3_retrieval_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "w3_retrieval_report.md").write_text(to_markdown(results, embedder.model), encoding="utf-8")
    for r in results:
        print(f"{r['config']}: R@1={r['recall_at_1']:.0%} R@3={r['recall_at_3']:.0%} R@5={r['recall_at_5']:.0%} "
              f"fact@5={r['fact_at_5']:.0%} MRR={r['mrr_at_5']:.2f} leaks={r['leaked_chunks']} "
              f"postfilter R@5={r['postfilter_recall_at_5']:.0%} nameless={r['postfilter_nameless_recall_at_5']:.0%}")
    # Gate applies to the first config (primary). Extra configs are ablation only.
    primary = results[0]
    ok = primary["leaked_chunks"] == 0 and primary["recall_at_5"] >= 0.8
    print("RETRIEVAL", "PASS" if ok else "FAIL",
          f"(gate on {primary['config']}: Recall@5 >= 80% and 0 leaks; ablation configs are informational)")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
