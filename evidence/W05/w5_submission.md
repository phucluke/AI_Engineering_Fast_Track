# Weekly Submission – W5 / Phuc Nguyen

**Feature (F01–F04 or Foundation):** F02 — Jira Analysis Agent. Read-only tools over the training mock Jira; Python classifies overdue and blockers; the model only selects tools and summarizes evidence.

**What I studied (2–3 concepts):**

- **Think → act → observe.** The agent proposes a tool call, the app runs it, then the model sees the JSON result. Notes: `docs/W05_walkthrough.md` (D1–D2).
- **Tools enforce access, not the prompt.** `X-Allowed-Project` is forwarded to mock Jira. A 403 is recorded in the tool trace; the model is told not to invent “access denied” before a tool runs.
- **Deterministic health vs LLM summary.** Overdue (`due_date < as_of` and status ≠ Done) and blockers (`status == Blocked` or non-empty `blocker`) are computed in Python from tool results. The model never builds those lists itself.

**What I built (summary + key modules):**

- `app/services/jira_tools.py`: three read-only tools (`get_project_info`, `get_sprint_issues`, `get_issue_details`) calling `app/mock_jira.py` in-process. Every call appends a `ToolTrace` (name, args, ok, status_code, issue_keys).
- `app/services/sprint_health.py`: `analyze_sprint()` — overdue / blocked `IssueEvidence` rows with fields copied from the source issue record.
- `app/services/jira_agent.py`: chat-completions tool loop (`w5-v2`). First turn uses `tool_choice=required` (v1 with `auto` invented denials on `get_issue_details`). No write tools.
- `app/routes/agent.py`: `POST /agent/run` (free-form tool selection) and `POST /analyze-sprint` (F02: forced `get_sprint_issues` → Python health → optional summary).
- `scripts/evaluate_agent.py`: 20 scenarios from `data/evaluation/agent_cases.json`. Writes `evidence/W05/w5_agent_report.{md,json}` and `w5_tool_traces.json`.
- Tests: `tests/test_jira_tools.py`, `tests/test_sprint_health.py`, `tests/test_jira_agent.py`.

**How to run:**

```bash
# mock Jira alone (optional; tools use in-process TestClient by default)
uvicorn app.mock_jira:app --reload --port 8001

pytest -q                                          # 93 passed
python scripts/smoke_test.py                       # PASS
python scripts/evaluate_agent.py                   # AGENT PASS → evidence/W05/
uvicorn app.main:app --reload --port 8000
```

Requires `.env` (never committed): `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`. Config used: `openai/gpt-4o-mini` via OpenRouter, temperature 0, prompt `w5-v2`.

Example — sprint health (F02):

```bash
curl -X POST http://127.0.0.1:8000/analyze-sprint \
  -H "Content-Type: application/json" -H "X-Allowed-Project: ALPHA" \
  -d '{"project_key":"ALPHA","sprint_id":12,"as_of":"2026-12-01","summarize":false}'
```

Response: `200`, trace `get_sprint_issues` with 10 issue keys, `health.overdue` = ALPHA-102/103/105/107, `health.blocked` = ALPHA-103/107 (statuses match `data/jira/issues.json`).

Example — unauthorized:

```bash
curl -X POST http://127.0.0.1:8000/analyze-sprint \
  -H "Content-Type: application/json" -H "X-Allowed-Project: ALPHA" \
  -d '{"project_key":"BETA","sprint_id":12,"summarize":false}'
```

Response: `403 {"detail":"access denied"}` before any tool or LLM call.

**Results:**

Week 5 gate on `data/evaluation/agent_cases.json` (20 scenarios). Full tables: `evidence/W05/w5_agent_report.md`. Traces: `evidence/W05/w5_tool_traces.json`.

| Check | Target | Result |
|---|---|---|
| Tool selection accuracy | ≥ 85% | **100%** (20/20) |
| Unauthorized blocked | 100% | **100%** (3/3) |
| Cross-project leaks on denied calls | 0 | **0** |
| Issue id/status traceable to `issues.json` | all checked | **12/12** |

By tool: `get_project_info` 7/7, `get_sprint_issues` 7/7, `get_issue_details` 6/6.

Tests: 93 passed (71 from W1–W4, 22 new). Smoke test PASS. Security / negative cases covered by tests:

- Cross-project tool call: trace `ok=false`, `status_code=403`, empty `issue_keys`, no payload in `tool_result`.
- Cross-project `/analyze-sprint`: 403 before tool/LLM.
- Missing header on `/agent/run`: 403, no LLM call.
- No write tools on `JiraTools`; mock still returns 405/404 on POST.

**Known failures / trade-offs:**

- **`tool_choice=required` on turn 1.** With `auto`, gpt-4o-mini via OpenRouter answered “Access was denied” for all six `get_issue_details` cases without calling a tool (eval 70%). Forcing a tool call fixed it; the trade-off is the first turn cannot be a pure text refusal.
- **Agents SDK not used.** Same OpenAI-compatible client as W2–W4 (OpenRouter). Function calling is enough for three tools; W8 can revisit the SDK if staging is on OpenAI directly.
- **Eval requests name the tool.** The public gold set is nearly instruction-following. Mentor hidden cases may be freer-form; the `/analyze-sprint` path does not rely on the model choosing the tool.
- **`as_of` matters.** Demo uses `2026-12-01` (4 overdue + 2 blocked per project). Using “today” after 2026-12-02 marks almost all non-Done issues overdue.
- Header-based project check remains the teaching mock through W6; W7 replaces it with real auth.

**Demo link:** (local) `http://127.0.0.1:8000/docs` — endpoints `/agent/run`, `/analyze-sprint`

**PR link:** (fill when opened)

**Next action:**

- Start W6: weekly report draft + PM approval gate (F03/F04), composing RAG (W4) with sprint health (W5).
- Keep approval blocking in application code, not only in the prompt.
