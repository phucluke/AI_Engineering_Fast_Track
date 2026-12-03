# Weekly Submission – W3 / Phuc Nguyen

**Feature (F01–F04 or Foundation):** Foundation for F01. Document search on pgvector: ingest 15 documents, `POST /search` with project scope enforced in SQL. No answer generation yet (that is W4).

**What I studied (2–3 concepts):**

- Embeddings and cosine distance (`<=>` in pgvector). Query and documents must use the same embedding model. Notes: `docs/W03_knowledge_guide.md` (sections 2–3).
- Chunking and top-k: chunk size trades off match precision against context. Measured here with two configs (400 words / 60 overlap vs 40 / 10).
- Pre-filter vs post-filter: filtering by project after top-k loses correct results and can expose unauthorized chunks. Measured below (nameless baseline: 35% vs 100%).

**What I built (summary + key modules):**

- `sql/schema.sql`: `documents` and `chunks` (`vector(1536)`, `project_id` and `config` columns, `char_start`/`char_end` offsets for citation, HNSW cosine index).
- `app/rag/chunking.py`: word-window chunker with offsets (`size`, `overlap`). Sizes are words, not model tokens. One word is about 1.3 tokens.
- `app/rag/embeddings.py`: OpenAI-compatible embedding client (`text-embedding-3-small`, 1536 dims). Errors are reduced to the exception class name, so no SDK message is logged or returned.
- `app/rag/store.py`: pgvector store. `project_id` filter is in `WHERE`, before `ORDER BY ... LIMIT`. `hnsw.iterative_scan = relaxed_order` is set per query.
- `app/rag/ingest.py` + `scripts/ingest_documents.py`: reads `manifest.json` (15 docs, fails if not 15), skips unchanged files via `source_hash`.
- `app/routes/search.py` + `app/main.py`: `POST /search`. Checks `X-Allowed-Project` (403) before any embedding or DB call, then project exists (404), then embeds and searches. Results are filtered by project again (defense in depth).
- `scripts/evaluate_retrieval.py`: 20 queries from `data/evaluation/retrieval_gold.json` (gold not modified). Writes `evidence/W03/w3_retrieval_report.{json,md}`.

**How to run:**

```bash
docker compose up -d db
python scripts/ingest_documents.py                      # INGEST PASS: 15/15 (w400o60)
python scripts/ingest_documents.py --chunk-size 40 --chunk-overlap 10   # ablation (w40o10)
python scripts/evaluate_retrieval.py --configs w400o60 w40o10           # RETRIEVAL PASS
pytest -q                                               # 46 passed
python scripts/smoke_test.py                            # PASS
uvicorn app.main:app --reload --port 8000
```

Requires `.env` (never committed): `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `DATABASE_URL`. Optional: `OPENAI_EMBEDDING_MODEL`.

**Example request / response (project scope):**

Request (correct project):

```bash
curl -X POST http://127.0.0.1:8000/search -H "Content-Type: application/json" \
  -H "X-Allowed-Project: ALPHA" \
  -d '{"query":"When is the UAT sign-off date?","project_id":"ALPHA"}'
```

Response: `200`, five hits, all `project_id: "ALPHA"`. Top hit `REQ-04`, score 0.65. Each hit has `source.path`, `chunk_index`, `char_start`, `char_end`.

Request (cross-project, header ALPHA, body BETA): `403 {"detail":"access denied"}`. No embedding call and no DB query happen.

Request without header: `403`. Unknown project with matching header (ZETA): `404`.

Request with no answer in the corpus ("office coffee brand", GAMMA): `200` with five GAMMA hits, but the best score is 0.099. Answer refusal is W4's job; a score threshold will be needed there.

**Results:**

Retrieval evaluation on 20 queries (`evidence/W03/w3_retrieval_report.md`):

| config | Recall@1 | Recall@3 | Recall@5 | fact@5 | MRR@5 | leaked chunks | pre-filter avg chunks | post-filter Recall@5 (name in question) | post-filter Recall@5 (name removed) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| w400o60 (default, gate) | 25% | 65% | **100%** | 100% | 0.48 | 0 | 5.00 | 95% | 35% |
| w40o10 (ablation) | 25% | 60% | 75% | 100% | 0.44 | 0 | 5.00 | 65% | 20% |

Gate: Recall@5 ≥ 80% and 0 leaks on the default config. **PASS.**

Test counts: 46 passed (chunking, search API with fake store/embedder, pgvector DB tests with a deterministic hashing embedder). Smoke test PASS.

Security cases for this week (checked by tests and by the live API above):

- Cross-project request (header ALPHA, body BETA): 403, no upstream call.
- Missing header: 403.
- Unknown project: 404.
- `top_k` outside 1–20 and empty query: 422.
- Embedding failure: 502, error detail does not include the SDK message.
- Database failure: 503, error detail does not include the DB message.
- Filter runs before top-k: test `test_filter_runs_before_top_k` (query equal to a BETA chunk, filter ALPHA, still returns 5 ALPHA chunks).

**Known failures / trade-offs:**

- Recall@1 is 25%. The right document is often in the top 3, but not first. REQ-01 and REQ-04 (both ALPHA) share vocabulary (UAT, owner, scope). W4 should pass the top-5 chunks to the model and let it choose; a reranker is a later option.
- Retrieval gold is not strict. RET-04 and RET-16 ask the same question with different gold docs. Recall counts a hit when any gold doc is in top-5.
- `fact@5` is 100% in both configs, so it does not discriminate. The same fact (for example `2026-12-03`) appears in more than one document, so a fact check passes even when the gold doc is missed. Reported for transparency; not used for the gate.
- The chunk-size ablation shows a real trade-off: 40-word chunks lose 5 of 20 queries at Recall@5 (RET-10, RET-12, RET-15, RET-19, RET-20). Top-5 chunks come from fewer documents, so the gold doc drops out.
- The post-filter baseline is only 15 documents. The gap (35% vs 100%) is measured on this corpus, not on production scale.
- Chunks are word windows, not paragraph-aware. A fact cut between two chunks is possible; `fact@5` did not catch it on this corpus.
- Header-based project check is the W2–W6 mock. It is not authentication; W7 replaces it.
- No score threshold yet: an unanswerable query still returns five chunks with low scores.
- `evidence/W03/` results depend on the embedding model. Changing it requires re-ingesting both configs.

**Demo link:** (to fill: screen recording or local demo video)

**PR link:** (to fill after push)

**Next action:**

- W4: build the answer step on top of `VectorStore.search` / `POST /search`. The model answers only from returned chunks, cites `chunk_id` and `source`, and refuses when no chunk supports the answer. Add a score threshold and a conflict rule for two documents that disagree on the same fact.
- Fix Recall@1 first: RET-10 ranks TEC-02 above the gold TEC-05 (rank 5). Inspect top-1 errors before changing chunking.

**Trạng thái xác nhận:** không có secret trong git hay log (kiểm tra bằng `git grep` trước khi commit). Key chỉ đọc từ `.env`, `.env` nằm trong `.gitignore`.
