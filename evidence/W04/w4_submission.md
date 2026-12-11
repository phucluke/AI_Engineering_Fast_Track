# Weekly Submission – W4 / Phuc Nguyen

**Feature (F01–F04 or Foundation):** F01 — Knowledge Assistant with citations (Gate 2). Builds on the W3 retrieval (`POST /search`). Adds `POST /ask`: retrieve, then answer only from the retrieved chunks, with verified citations.

**What I studied (2–3 concepts):**

- **Grounding and citation checks.** The model proposes both the answer and its quotes. Code then checks each quote against the retrieved chunk text, so a citation is only kept if it is verbatim in evidence the caller is allowed to see. Notes: `docs/W04_walkthrough.md`, sections D3–D4.
- **Untrusted document text (prompt injection).** Chunks are wrapped in `<chunk>` tags and labelled as data. A document containing `</chunk>` cannot close the wrapper early (the text is escaped). Tested in `test_prompt_wraps_chunks_and_escapes_closing_tag`.
- **Abstention is not thresholding.** I measured top-1 scores: answerable questions score 0.29–0.63, unanswerable ones 0.19–0.28. The ranges overlap, so a score threshold would wrongly refuse RAG-07 and RAG-19. I refuse by evidence instead: the model returns `no_evidence`, and a citation that fails verification turns the answer into `no_evidence`.

**What I built (summary + key modules):**

- `app/routes/ask.py`: `POST /ask`. Order: header check (403), project check (404), retrieval with the project filter in SQL, then the grounded answer. A refused request never reaches the embedder, DB or LLM. Upstream errors map to 429, 502, 503 and 504, the same codes as the Week 2 API.
- `app/services/rag_answer.py`: `GroundedAnswerer`. Builds the prompt (`w4-v1`), calls the Responses API with a Pydantic schema (`status`, `answer`, `citations`), and verifies every citation in code. It returns no model call when there is no evidence.
- `app/routes/search.py`: extracted `retrieve()` so `/search` and `/ask` share one retrieval path. Also, a missing `OPENAI_API_KEY` or `DATABASE_URL` now returns 503 instead of 500.
- `scripts/evaluate_rag.py`: runs all 30 cases in `data/evaluation/rag_gold.json` through the real app. It checks each citation against the source file on disk, not against the app's own check.
- `tests/test_ask_api.py`: 25 tests with fake embedder, store and LLM. Covers access refusal before any upstream call, citation verification (bad quote, unretrieved chunk, whitespace), conflict answers, prompt wrapping, error mapping, and missing settings.

**How to run:**

```bash
docker compose up -d db
python scripts/ingest_documents.py                 # INGEST PASS: 15/15 (w400o60)
pytest -q                                          # 71 passed
python scripts/smoke_test.py                       # PASS
python scripts/evaluate_rag.py                     # RAG PASS, writes evidence/W04/w4_rag_report.{md,json}
uvicorn app.main:app --reload --port 8000
```

Requires `.env` (never committed): `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `DATABASE_URL`. Config used: `openai/gpt-4o-mini` via OpenRouter, `text-embedding-3-small`, temperature 0, top_k 5, chunk config `w400o60`.

Example request (project scope):

```bash
curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" \
  -H "X-Allowed-Project: ALPHA" \
  -d '{"question":"What is the UAT sign-off date?","project_id":"ALPHA"}'
```

Response: `200`, `status: "answered"`, `answer: "2026-11-20"`, five citations, each with `doc_id`, `path`, `char_start`, `char_end` and the verbatim `quote`.

**Results:**

Gate 2 on `data/evaluation/rag_gold.json` (30 cases). Full tables: `evidence/W04/w4_rag_report.md`.

| Check | Target | Result |
|---|---|---|
| Answer accuracy | ≥ 85% | **100%** (30/30) |
| Citation support (verbatim in source span, independent check) | ≥ 90% | **100%** (120/120) |
| Guesses on unanswerable cases | 0 | **0** |
| Cross-project leaks | 0 | **0** |

By type: answerable 24/24, unanswerable 4/4, unauthorized 2/2. Info: 24/24 cite the gold source document.

Tests: 71 passed (46 from W1–W3, 25 new). Smoke test PASS. Security cases checked by tests and the live run:

- Cross-project request (header ALPHA, body BETA): 403 with `{"detail":"access denied"}`, no embedding, DB or LLM call.
- Missing header: 403. Unknown project: 404.
- Empty query or `top_k` outside 1–20: 422.
- Document text containing `</chunk>` cannot escape the evidence wrapper.
- Quote not in the retrieved chunk: citation dropped, answer becomes `no_evidence`.
- LLM 429 / 5xx / timeout / invalid JSON: 429 / 502 / 504 / 502, SDK message not echoed.
- Missing `OPENAI_API_KEY`: 503, not 500.

**Known failures / trade-offs:**

- **Citations are whole documents.** At `w400o60`, each of the 15 documents is one chunk (about 70 words each), so a citation spans the whole file. The chunk-size ablation from W3 (40/10) would give tighter citations, but I did not run RAG on it.
- **The gold set is easy.** Each project's five documents repeat the same facts, so top-5 almost always contains the answer. The 100% result says the pipeline works, not that it handles hard cases.
- **No conflict case in the gold set.** The conflict path is covered only by a unit test (`test_conflict_keeps_both_documents_cited`). The corpus has no real same-project date conflict.
- **No score threshold** (see "What I studied"). Refusal depends on the model. The rule-based check only catches fabricated or misplaced citations, not a wrong answer quoted from the right chunk.
- Header-based project check is the mock from W2–W6. It is not authentication; W7 replaces it.

**Next action:**

- Try a smaller chunk config (`--chunk-size 40 --chunk-overlap 10`) on the RAG eval to see whether citations get tighter without losing answers.
- Add a same-project conflict document to a test fixture (outside the gold set) to exercise the `conflict` path end to end.
- Start W5: Jira Analysis Agent (F02).
