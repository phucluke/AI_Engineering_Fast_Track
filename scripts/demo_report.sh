#!/usr/bin/env bash
# Week 6 demo over HTTP. Start the app first: uvicorn app.main:app --port 8000
# Usage: bash scripts/demo_report.sh [base_url]
set -euo pipefail
B=${1:-http://127.0.0.1:8000}; P='X-Allowed-Project: ALPHA'; U='X-User-Id: pm-alpha'; J='Content-Type: application/json'
RID=$(curl -s -X POST $B/reports/weekly -H "$J" -H "$P" -H "$U" -d '{"project_key":"ALPHA","sprint_id":12,"as_of":"2026-12-01"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["report_id"])')
echo "report $RID"
s(){ python3 -c 'import sys,json; d=json.load(sys.stdin); print({k:d[k] for k in ("status","version","reviewer_id","sent_at","detail") if k in d})'; }
echo "send while draft:"; curl -s -w ' HTTP %{http_code}\n' -X POST $B/reports/$RID/send -H "$P" -H "$U"
echo "submit:"; curl -s -X POST $B/reports/$RID/submit -H "$J" -H "$P" -H "$U" -d '{"version":1}' | s
echo "send while awaiting_review:"; curl -s -w ' HTTP %{http_code}\n' -X POST $B/reports/$RID/send -H "$P" -H "$U"
echo "BETA PM reads it:"; curl -s -w ' HTTP %{http_code}\n' $B/reports/$RID -H 'X-Allowed-Project: BETA' -H 'X-User-Id: pm-beta'
echo "approve:"; curl -s -X POST $B/reports/$RID/approve -H "$J" -H "$P" -H "$U" -d '{"version":1}' | s
echo "send:"; curl -s -X POST $B/reports/$RID/send -H "$P" -H "$U" | s
echo "audit:"; curl -s $B/reports/$RID/audit -H "$P" -H "$U" | python3 -c 'import sys,json; [print(a["action"],a["actor"],a["from_status"],"->",a["to_status"],"v%d"%a["version"],a["detail"]) for a in json.load(sys.stdin)]'
