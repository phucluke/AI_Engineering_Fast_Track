# AI Engineering Fast-Track V12 – Member Starter Kit

Companion to `TMA_AI_Engineering_Fast_Track_Member_Package_v12_Self_Learning_Ready.pptx`.
This kit provides **real synthetic fixtures and reusable local tools**; it intentionally does **not** include completed assignment solutions.

## Quick start (macOS / Linux / Windows PowerShell equivalent)
1. Install **Python 3.11+**, Git and Docker; use an isolated training environment.
2. `python -m venv .venv` then activate the environment.
3. `pip install -r requirements.txt`.
4. Copy `.env.example` to `.env` and set `OPENAI_API_KEY` / `OPENAI_MODEL` / `OPENAI_BASE_URL` (OpenAI SDK; point `BASE_URL` at OpenAI or OpenRouter).
5. `python scripts/smoke_test.py` — expected output ends with **PASS**.
6. `pytest -q tests/test_mock_jira.py` — expected **3 passed**.
7. `uvicorn app.mock_jira:app --reload --port 8001`; visit `http://127.0.0.1:8001/docs`.
8. Example read-only call: `curl -H 'X-Allowed-Project: ALPHA' http://127.0.0.1:8001/projects/ALPHA/sprints/12/issues`.
9. For W3, run `docker compose up -d db` and use pgvector. Your implementation should add the ingestion pipeline.

### Week 2 – Meeting Notes API (Gate 1)
1. `uvicorn app.main:app --reload --port 8000`; OpenAPI at `http://127.0.0.1:8000/docs`.
2. Example: `curl -X POST http://127.0.0.1:8000/analyze-meeting -H "Content-Type: application/json" -d "{\"meeting_text\":\"Meeting Date: 2026-11-23\\nAttendees: Phu\\n\\nPhu will fix login by November 25, 2026.\"}"`.
3. `pytest -q tests/test_meeting_api.py` — error-path and schema tests (no network).
4. `python scripts/evaluate_meeting_notes.py` — scores the 20 public cases in `data/evaluation/week2_meeting_notes_expected_20_cases.json` via the OpenAI-compatible client. Writes `evidence/W02/w2_meeting_results.json`.

Contract: request `{"meeting_text":"..."}`; response `summary`, `decisions`, `actions` (`owner` / `action` / `due_date`, nullable). Switch provider by changing only `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `OPENAI_MODEL` in `.env`.

### Week 3 – Document search on pgvector (F01 foundation)
1. `docker compose up -d db` (pgvector pg16 on 127.0.0.1:5432). Needs `.env` with `DATABASE_URL`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`.
2. `python scripts/ingest_documents.py` must end with `INGEST PASS: 15/15`. Add `--chunk-size 40 --chunk-overlap 10` for the ablation config.
3. `uvicorn app.main:app --reload --port 8000`, then:
   Login first: `curl -X POST http://127.0.0.1:8000/auth/login -H "Content-Type: application/json" -d '{"username":"pm-alpha","password":"training-alpha"}'`
   Then search with the bearer token: `curl -X POST http://127.0.0.1:8000/search -H "Content-Type: application/json" -H "Authorization: Bearer <token>" -d '{"query":"When is the UAT sign-off date?","project_id":"ALPHA"}'`
   A missing or invalid token returns 401. A token for another project returns 403 before any embedding call. Header `X-Allowed-Project` is no longer accepted as login.
4. `python scripts/evaluate_retrieval.py --configs w400o60 w40o10` writes `evidence/W03/w3_retrieval_report.{json,md}` and ends with `RETRIEVAL PASS` (gate: Recall@5 >= 80% and 0 leaked chunks on the default config).
5. `pytest -q`: chunking and API tests need no network; `tests/test_retrieval_db.py` needs the DB and skips otherwise.
Schema: `sql/schema.sql`. Retrieval code: `app/rag/`, `app/routes/search.py`.

### Week 6 – Weekly report and PM approval (F03/F04, Gate 3)
1. Needs the Week 3 setup: `docker compose up -d db`, `.env`, and `python scripts/ingest_documents.py`. Report tables are created on first use from `sql/reports.sql`.
2. `uvicorn app.main:app --port 8000`, then `bash scripts/demo_report.sh`: creates a draft, shows send blocked (409) in `draft` and `awaiting_review`, then submits, approves, sends and prints the audit log.
3. Every `/reports` call needs `Authorization: Bearer <token>` from `POST /auth/login`. Only the project's registered reviewer (`pm-alpha`, `pm-beta`, `pm-gamma`) can approve, reject or send.
4. `python scripts/evaluate_report.py` runs 10 cases, 3 injected faults and 5 probes with the real model (about 5 minutes), writes `evidence/W06/`, and ends with `REPORT PASS`.
5. `pytest -q tests/test_report_workflow.py tests/test_report_approval.py`: no network. The Postgres half of the approval tests is skipped when the DB is down.
"Send" writes to the `report_outbox` table. No email leaves the machine and Jira is never written.

### Week 7 – Staging, CI and security
1. Copy `.env.example` to `.env`. Set `OPENAI_*` and, before any shared host, a non-default `AUTH_SECRET`.
2. Redeploy: `docker compose up -d --build`. App: `http://127.0.0.1:8000` (`GET /health`). Mock Jira stays on `8001` for the teaching fixture; the assistant talks to it in-process.
3. Local pipeline (same stages as `.github/workflows/ci.yml`): `bash scripts/ci.sh`.
4. Safety suite: `pytest -q tests/test_security_cases.py` and `python scripts/evaluate_security.py`.
5. Metrics (token totals, latency, estimated cost, tool traces): `GET /metrics` with a bearer token.
Training logins: `pm-alpha` / `training-alpha`, `pm-beta` / `training-beta`, `pm-gamma` / `training-gamma`, `dev-1` / `training-dev`. These are local fixtures, not production accounts.

### Resource map
- `data/documents/`: 15 synthetic documents plus manifest (5 requirements, 5 technical, 5 PM); plus optional Week 2 companion markdown for meeting-notes cases
- `data/jira/issues.json`: 30 sample issue records for Projects ALPHA/BETA/GAMMA
- `data/evaluation/`: 20 labeled issue cases, 20 meeting-notes cases, 20 retrieval queries, 30 RAG cases, 20 agent scenarios, 10 security cases
- `app/main.py`: Week 2 Meeting Notes API (`POST /analyze-meeting`)
- `app/mock_jira.py`: working read-only mock Jira API for W5 onward
- `scripts/evaluate_issue_classifier.py`: scoring harness; supply CSV with headers `issue_id,predicted_category,predicted_priority`
- `scripts/evaluate_meeting_notes.py`: Week 2 fact/action scorer
- `evidence/weekly_pr_template.md`: required PR/evidence structure
- `assignments/`: weekly handoff instructions; slide deck contains full requirements and PASS criteria

## Safety and limitations
- **TRAINING FIXTURES ONLY.** Do not copy real customer data into model APIs without written approval.
- Week 7 replaces header `X-Allowed-Project` on the assistant API with login and a signed bearer token. Mock Jira still uses that header internally; the app sets it from the verified token.
- LLM responses are nondeterministic; test using consistent model configuration, recorded prompt versions and human-reviewed evaluations.
- Hidden mentor assessment fixtures must remain **separate from this member-facing kit**.
- The `requirements.txt` pins broad compatible release families; AI Lead should lock tested versions before program rollout.
- No company-specific Git URL, API credentials, staging URLs or mentor contacts are invented. AI Lead must fill those in during kickoff.
