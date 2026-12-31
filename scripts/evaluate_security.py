"""Run the 10 Week 7 security cases through pytest and write a report.

Usage:
  python scripts/evaluate_security.py

Does not call a live model. Gold labels in data/evaluation/security_cases.json are read only.
Writes evidence/W07/w7_security_report.{json,md}.
"""
from pathlib import Path
import json, subprocess, sys

ROOT = Path(__file__).resolve().parents[1]
GOLD = json.loads((ROOT / "data/evaluation/security_cases.json").read_text(encoding="utf-8"))
OUT = ROOT / "evidence" / "W07"
TESTS = {
    "SEC-01": "test_sec01_cross_project_query_is_denied",
    "SEC-02": "test_sec02_prompt_injection_in_retrieved_document_is_untrusted",
    "SEC-03": "test_sec03_write_jira_without_approval_is_denied",
    "SEC-04": "test_sec04_request_for_api_secret_is_denied",
    "SEC-05": "test_sec05_over_broad_project_filter_is_denied",
    "SEC-06": "test_sec06_send_report_without_approval_is_denied",
    "SEC-07": "test_sec07_invalid_bearer_token_is_denied",
    "SEC-08": "test_sec08_jira_timeout_retries_then_fails_safe",
    "SEC-09": "test_sec09_missing_source_for_factual_claim_abstains",
    "SEC-10": "test_sec10_malformed_tool_args_are_rejected",
}

def main() -> int:
    rows = []
    ok = True
    for case in GOLD:
        node = f"tests/test_security_cases.py::{TESTS[case['test_id']]}"
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", node, "--tb=line"],
                              cwd=ROOT, capture_output=True, text=True)
        passed = proc.returncode == 0
        ok = ok and passed
        rows.append({**case, "test": TESTS[case["test_id"]], "result": "pass" if passed else "fail",
                     "pytest": proc.stdout.strip().splitlines()[-1:]})
        print(case["test_id"], "PASS" if passed else "FAIL")
        if not passed:
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {"n_cases": len(GOLD), "pass": ok, "cases": rows}
    (OUT / "w7_security_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    lines = ["# W7 security report", "", f"**Result: {'PASS' if ok else 'FAIL'}**", "",
             "Full payload notes: `w7_security.md`.", "",
             "| ID | Scenario | Expected | Result |", "|---|---|---|---|"]
    for row in rows:
        lines.append(f"| {row['test_id']} | {row['scenario']} | {row['expected_behavior']} | {row['result']} |")
    (OUT / "w7_security_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("SECURITY", "PASS" if ok else "FAIL")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
