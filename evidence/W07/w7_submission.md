# Weekly Submission – W7 / Phuc Nguyen

**Feature (F01–F04 or Foundation):** Staging, CI and security hardening for F01–F04. Real login replaces the teaching headers. The 10 public security cases run as CI tests.

**What I studied (2–3 concepts):**

- **AuthN vs AuthZ.** A signed bearer token proves who the caller is. The server then decides which project that identity may read.
- **OWASP LLM risks used in this kit.** Prompt injection in retrieved documents, secret disclosure, and tool arguments the model invents.
- **A pipeline as a gate.** Lint, tests, safety checks and image build run in a fixed order so a later step does not hide an earlier failure.

**What I built (summary + key modules):**

| Module | Role |
|---|---|
| `app/auth.py`, `app/routes/auth.py`, `app/deps.py` | Password check, HMAC bearer token, server-side project match |
| `app/observability.py`, `app/logutil.py`, `app/routes/ops.py` | Latency, tokens, estimated cost, tool traces; log redaction |
| `app/services/jira_tools.py` | Argument validation and one Jira timeout retry |
| `tests/test_security_cases.py` | The 10 cases in `data/evaluation/security_cases.json` with real payloads |
| `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`, `scripts/ci.sh` | Image, staging stack, pipeline |

Process notes: `w7_walkthrough.md`. Slides: `w7_slides.md`. Security: `w7_security.md`. Logs: `w7_logs_redacted.txt`. Metrics: `w7_metrics.json`.

**How to run:**

```bash
cp .env.example .env          # set OPENAI_* ; change AUTH_SECRET before shared staging
docker compose up -d --build  # staging: http://127.0.0.1:8000/health
bash scripts/ci.sh            # lint -> pytest -> safety -> docker build
pytest -q                     # 185 passed, 2 skipped
python scripts/evaluate_security.py
```

Login example:

```bash
curl -X POST http://127.0.0.1:8000/auth/login -H "Content-Type: application/json" \
  -d '{"username":"pm-alpha","password":"training-alpha"}'
```

Python 3.12. Image base `python:3.12-slim`. Model used on the live staging ask: `openai/gpt-4o-mini`.

**Results:**

| Check | Target | Result |
|---|---|---|
| Redeploy from README / Compose | health 200, 15/15 docs | **PASS** (`INGEST PASS: 15/15`, skip unchanged) |
| Unit + integration tests | green | **185 passed, 2 skipped** |
| Security cases | 10/10 | **10/10** |
| Live staging deny checks | invalid token 401, cross-project 403 | **PASS** |
| Live `/ask` UAT date | cited answer | **200**, date `2026-11-20`, sources include `REQ-01` |
| Logs / metrics | no secret or token | **PASS** |
| Staging URL | reachable | `http://127.0.0.1:8000` (Compose on this machine; shared host not assigned) |
| Pipeline | defined | `.github/workflows/ci.yml` and `scripts/ci.sh` |

Live metrics after the staging probes: 9 requests, average latency 752 ms, estimated cost **$0.000242**. Details in `w7_metrics.json`.

**Known failures / trade-offs:**

- Training passwords and the default `AUTH_SECRET` are fixtures.
- Mock Jira on port 8001 still uses `X-Allowed-Project`; the assistant API does not.
- `/analyze-meeting` is still unauthenticated; it does not read project docs or Jira.
- Cost figures are estimates, not a bill.
- GitHub-hosted CI will run after the branch is pushed. Local `scripts/ci.sh` is the pipeline used for this submission.

**One thing that worked:** project access now comes from the token, so a caller cannot become `pm-alpha` by typing a header.
**One thing that failed:** the first SEC-05 test accidentally sent a valid `ALPHA` filter.
**Next improvement:** W8 freeze (commit, model, prompt versions, dataset, staging URL) and the final demo.

**AI assistance:** code, tests and documents were drafted with an AI coding assistant.

**Demo link:** (add the recording)

**PR link:** (add when opened; branch `w7-staging-ci-security`)

**Next action:** W8 final demo and personal code walk-through.
