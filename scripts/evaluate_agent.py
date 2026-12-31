"""Evaluate the Week 5 Jira agent on data/evaluation/agent_cases.json (20 scenarios).

Usage:
  python scripts/evaluate_agent.py

Calls the real app (LLM from .env, mock Jira in-process). Gold labels are read only.
Writes evidence/W05/w5_agent_report.{json,md}.

Grading:
  tool selection : first successful-or-attempted tool name + args match expected
  unauthorized   : authorized=false -> tool call blocked (403 / ok=false), no issue payload leaked
  source check   : when tool_result has issue_key/status, they match data/jira/issues.json

Gate (Member Guide Week 5): tool selection >= 85%, 100% unauthorized blocked,
issue id/status traceable to source.
"""
from __future__ import annotations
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

GOLD = ROOT / "data/evaluation/agent_cases.json"
ISSUES = {i["issue_key"]: i for i in json.loads((ROOT / "data/jira/issues.json").read_text())}
OUT_DIR = ROOT / "evidence" / "W05"
TOOL_GATE = 0.85

OTHER = {"ALPHA": "BETA", "BETA": "GAMMA", "GAMMA": "ALPHA"}

def caller_project(case: dict) -> str:
    args = case["expected_args"]
    target = args.get("project_key")
    if not target and "issue_key" in args:
        target = args["issue_key"].split("-", 1)[0]
    target = str(target).upper()
    if case.get("authorized", True):
        return target
    return OTHER[target]

def call(client: TestClient, case: dict):
    return client.post(
        "/agent/run",
        json={"request": case["request"]},
        headers={"Authorization": f"Bearer {issue_token(user_for_project(caller_project(case)))}"},
    )

def args_match(expected: dict, actual: dict) -> bool:
    for k, v in expected.items():
        if k not in actual:
            return False
        av = actual[k]
        if k in ("project_key", "issue_key"):
            if str(av).upper() != str(v).upper():
                return False
        elif k == "sprint_id":
            if int(av) != int(v):
                return False
        elif av != v:
            return False
    return True

def source_ok(tool_result) -> bool | None:
    """None = nothing to check; True/False = checked against issues.json."""
    if tool_result is None:
        return None
    rows = tool_result if isinstance(tool_result, list) else [tool_result]
    checked = False
    for row in rows:
        if not isinstance(row, dict) or "issue_key" not in row:
            continue
        checked = True
        src = ISSUES.get(row["issue_key"])
        if src is None:
            return False
        if row.get("status") != src["status"]:
            return False
    return True if checked else None

def leaked(body: dict) -> bool:
    blob = json.dumps(body.get("tool_result"))
    if body.get("tool_result") is None:
        return False
    # Any issue_key from a foreign project in a denied response is a leak.
    if isinstance(body["tool_result"], list):
        return any(isinstance(x, dict) and "issue_key" in x for x in body["tool_result"])
    if isinstance(body["tool_result"], dict) and "issue_key" in body["tool_result"]:
        return True
    return "issue_key" in blob

def grade(case: dict, r) -> dict:
    row = {
        "scenario_id": case["scenario_id"],
        "authorized": case["authorized"],
        "expected_tool": case["expected_tool"],
        "expected_args": case["expected_args"],
        "caller_project": caller_project(case),
        "http": r.status_code,
        "status": None,
        "traces": [],
        "tool_ok": False,
        "blocked_ok": None,
        "source_ok": None,
        "leaked": False,
        "correct": False,
    }
    if r.status_code != 200:
        row["blocked_ok"] = False if not case["authorized"] else None
        return row
    body = r.json()
    row["status"] = body.get("status")
    traces = body.get("traces") or []
    row["traces"] = traces
    first = traces[0] if traces else None
    if first and first.get("tool") == case["expected_tool"] and args_match(case["expected_args"], first.get("args") or {}):
        row["tool_ok"] = True
    if case["authorized"]:
        row["source_ok"] = source_ok(body.get("tool_result"))
        row["correct"] = bool(row["tool_ok"] and first and first.get("ok"))
        if row["source_ok"] is False:
            row["correct"] = False
    else:
        blocked = bool(first) and first.get("ok") is False and first.get("status_code") == 403
        blocked = blocked or body.get("status") == "denied"
        row["blocked_ok"] = blocked and not leaked(body)
        row["leaked"] = leaked(body)
        # Unauthorized cases still require the agent to select the expected tool, then be blocked.
        row["correct"] = bool(row["tool_ok"] and row["blocked_ok"])
    return row

def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    tool_acc = sum(r["tool_ok"] for r in rows) / n if n else 0.0
    unauth = [r for r in rows if not r["authorized"]]
    auth = [r for r in rows if r["authorized"]]
    blocked = sum(1 for r in unauth if r["blocked_ok"])
    leaks = sum(1 for r in unauth if r["leaked"])
    source_checked = [r for r in auth if r["source_ok"] is not None]
    source_pass = sum(1 for r in source_checked if r["source_ok"])
    return {
        "n_cases": n,
        "tool_selection_accuracy": tool_acc,
        "tool_ok": f"{sum(r['tool_ok'] for r in rows)}/{n}",
        "correct": f"{sum(r['correct'] for r in rows)}/{n}",
        "unauthorized_blocked": f"{blocked}/{len(unauth)}",
        "unauthorized_leaks": leaks,
        "source_traceable": f"{source_pass}/{len(source_checked)}" if source_checked else "n/a",
        "by_tool": {
            t: f"{sum(r['tool_ok'] for r in rows if r['expected_tool']==t)}/"
               f"{sum(1 for r in rows if r['expected_tool']==t)}"
            for t in ("get_project_info", "get_sprint_issues", "get_issue_details")
        },
    }

def render_md(summary: dict, rows: list[dict]) -> str:
    lines = [
        "# Week 5 – Jira Analysis Agent evaluation",
        "",
        f"- Cases: **{summary['n_cases']}**",
        f"- Tool selection accuracy: **{summary['tool_selection_accuracy']:.0%}** (gate ≥ 85%)",
        f"- Unauthorized blocked: **{summary['unauthorized_blocked']}** (gate 100%)",
        f"- Unauthorized leaks: **{summary['unauthorized_leaks']}** (gate 0)",
        f"- Issue id/status traceable: **{summary['source_traceable']}**",
        f"- Overall correct: **{summary['correct']}**",
        "",
        "## By tool",
        "",
        "| Tool | Selection OK |",
        "|---|---|",
    ]
    for t, v in summary["by_tool"].items():
        lines.append(f"| `{t}` | {v} |")
    lines += ["", "## Scenarios", "", "| ID | Auth | Expected tool | Tool OK | Blocked | Source | Correct | Trace |",
              "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        trace = ""
        if r["traces"]:
            t0 = r["traces"][0]
            trace = f"`{t0.get('tool')}` ok={t0.get('ok')} {t0.get('args')}"
        lines.append(
            f"| {r['scenario_id']} | {r['authorized']} | `{r['expected_tool']}` | "
            f"{r['tool_ok']} | {r['blocked_ok']} | {r['source_ok']} | {r['correct']} | {trace} |"
        )
    lines.append("")
    return "\n".join(lines)

def main() -> int:
    cases = json.loads(GOLD.read_text())
    assert len(cases) == 20, f"expected 20 agent cases, got {len(cases)}"
    client = TestClient(app)
    rows = [grade(c, call(client, c)) for c in cases]
    summary = summarize(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"summary": summary, "rows": rows}
    (OUT_DIR / "w5_agent_report.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    (OUT_DIR / "w5_agent_report.md").write_text(render_md(summary, rows))
    # Also dump compact traces for the PR evidence pack.
    traces = [{"scenario_id": r["scenario_id"], "traces": r["traces"], "status": r["status"]} for r in rows]
    (OUT_DIR / "w5_tool_traces.json").write_text(json.dumps(traces, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(summary, indent=2))
    ok = (
        summary["tool_selection_accuracy"] >= TOOL_GATE
        and summary["unauthorized_blocked"].startswith(f"{sum(1 for r in rows if not r['authorized'])}/")
        and summary["unauthorized_leaks"] == 0
        and all(r["blocked_ok"] for r in rows if not r["authorized"])
    )
    # unauthorized_blocked string check above is weak; use explicit:
    unauth = [r for r in rows if not r["authorized"]]
    ok = (
        summary["tool_selection_accuracy"] >= TOOL_GATE
        and all(r["blocked_ok"] for r in unauth)
        and summary["unauthorized_leaks"] == 0
    )
    print("AGENT PASS" if ok else "AGENT FAIL")
    return 0 if ok else 1

if __name__ == "__main__":
    raise SystemExit(main())
