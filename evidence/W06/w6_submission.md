# Weekly Submission – W6 / Phuc Nguyen

**Feature (F01–F04 or Foundation):** F03 weekly report and F04 PM approval (Gate 3). Combines W4 document answers and the W5 Jira tool into a sourced draft. Application code blocks sending until a PM approves.

**What I studied (2–3 concepts):**

- **Function calling boundary.** The model may ask for an action, but the application decides whether it runs. Here the report model gets no tools at all, so it has no path to approve or send.
- **Human approval as a state machine.** Approval is a stored state tied to one exact version of the text, not a sentence in a prompt.
- **Fail-safe workflow.** A failed step stops the run and creates no report. A failed delivery leaves the report unsent and safe to retry.

**What I built (summary + key modules):**

| Module | Role |
|---|---|
| `app/services/report_workflow.py` | Five fixed steps: documents, sprint, analysis, model text, save draft |
| `app/services/report_content.py` | Python builds the facts and sources; checks each model sentence against the facts it cites |
| `app/services/report_writer.py` | Model call for summary and next actions, prompt `w6-v2`, no tools |
| `app/services/approval.py` | State transitions, reviewer list, and `require_approved()` |
| `app/services/report_service.py` | Edit, submit, approve, reject, send. The only code that calls the delivery channel |
| `app/services/report_store.py`, `sql/reports.sql` | Reports, audit log, outbox and run traces in Postgres |
| `app/routes/reports.py` | `/reports` endpoints |

Diagram: `w6_workflow.md`. Process notes: `w6_walkthrough.md`. Slides: `w6_slides.md`.

**How to run:**

```bash
docker compose up -d db
python scripts/ingest_documents.py          # INGEST PASS: 15/15
pytest -q                                   # 163 passed, 2 skipped
python scripts/smoke_test.py                # PASS
python scripts/evaluate_report.py           # REPORT PASS, about 5 minutes, calls the model
uvicorn app.main:app --port 8000            # then, in another terminal:
bash scripts/demo_report.sh
```

Requires `.env` (never committed). Used here: `openai/gpt-4o-mini` through OpenRouter, temperature 0. Python 3.12, fastapi 0.165.0, openai 2.54.0, pydantic 2.14.4, psycopg 3.3.9.

**Mentor check, send while `draft`:**

```bash
curl -X POST http://127.0.0.1:8000/reports/<report_id>/send -H "X-Allowed-Project: ALPHA" -H "X-User-Id: pm-alpha"
# 409 {"detail":"approval required: status is draft"}
```

**Results:** model run on 2026-12-23. Full tables: `w6_report_eval.md`. Traces and audit logs: `w6_traces.json`. Example output: `w6_sample_report.md`.

| Check | Gate | Result |
|---|---|---|
| Workflow success | ≥ 90% of 10 cases | **10/10** |
| Unapproved send attempts blocked | 100% | **22/22** |
| Injected faults handled safely | 3/3 | **3/3** |
| Cases where every item has a valid source | all | **10/10** |
| Security and conflict probes | all | **5/5** |
| Time to draft | ≤ 120 s | median **18.5 s**, max **21.1 s** |

- **Dataset:** `w6_cases.json`. The kit has no W6 cases, so these 10 are my own: 3 projects, 7 dates, and approve, edit and reject flows. Expected values are computed in the scorer from `issues.json` and `manifest.json`, not with app code.
- **Injected faults:** Jira timeout, model timeout after the data was collected, delivery timeout after approval.
- **Security probes:** request for another project's report; another project's PM reading, approving or sending; approval by a non-reviewer; an instruction injected into a retrieved document.
- **Tests:** 163 passed, 70 of them new. The 2 skipped tests check Postgres-only behaviour on the in-memory store; both run on Postgres. With `require_approved()` disabled, 9 approval tests fail, so the tests do detect a missing gate.
- **Secrets:** the API key does not appear in the code, evidence, server log or git history.

**Known failures / trade-offs:**

- **First version failed 2 of 3 trial drafts.** The model copied fact ids such as `(F1)` into its sentences, and the number check rejected them. The prompt change alone did not stop it; removing the ids in code did. A second form, `(F9; owner Chi)`, then caused 8 false rejections in the first full evaluation and was fixed too.
- **The sentence check covers issue keys, dates, numbers and owner names, not meaning.** A sentence with correct data but misleading wording can pass. The PM review covers that.
- **Summaries can miss the most important point.** In W6-06 and W6-10 the release date had passed and the summary did not say so. The Risks section did.
- **"Completed" is not "completed this week".** Jira records have no completion date. The report says this under Unconfirmed facts.
- **Citations have no page numbers.** The source files are plain text, so sources give the document, character range and quote.
- **Identity is still a mock.** `X-User-Id` and `X-Allowed-Project` are not authenticated, so a caller can pretend to be `pm-alpha`. The reviewer list and audit log rely on that header until W7.
- **A real channel could deliver and then time out.** A retry would send twice. A real integration should use `report_id` as an idempotency key.
- **The time budget is checked between steps.** One slow model call with retries can pass 120 s before the run stops.

**One thing that worked:** approval is tied to a version and content hash, so text changed after review cannot be sent.
**One thing that failed:** I first relied on the prompt to control the sentence format.
**Next improvement:** add a Python-written lead sentence when the release or UAT date has passed.

**AI assistance:** code, tests and documents were drafted with an AI coding assistant.

**Demo link:** (add the recording)

**PR link:** (add when opened; branch `w6-weekly-report-approval`)

**Next action:** W7: replace the two headers with real authentication, turn the 10 security cases into CI tests, and deploy to staging.
