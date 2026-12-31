#!/usr/bin/env bash
# Week 6/7 demo over HTTP. Start the app first: uvicorn app.main:app --port 8000
# Usage: bash scripts/demo_report.sh [base_url]
# Reads demo passwords from AUTH_USERS in the environment or .env.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
if [ -f "$ROOT/.env" ]; then set -a; . "$ROOT/.env"; set +a; fi
B=${1:-http://127.0.0.1:8000}; J='Content-Type: application/json'
pass_for(){ python3 -c 'import os,sys
uid=sys.argv[1]
for rec in os.environ.get("AUTH_USERS","").split(";"):
    p=[x.strip() for x in rec.split("|")]
    if len(p)==4 and p[0]==uid:
        print(p[3]); raise SystemExit(0)
raise SystemExit("missing "+uid+" in AUTH_USERS")' "$1"; }
login(){ curl -s -X POST $B/auth/login -H "$J" -d "{\"username\":\"$1\",\"password\":\"$2\"}" | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])'; }
ALPHA=$(login pm-alpha "$(pass_for pm-alpha)")
BETA=$(login pm-beta "$(pass_for pm-beta)")
A="Authorization: Bearer $ALPHA"; BB="Authorization: Bearer $BETA"
RID=$(curl -s -X POST $B/reports/weekly -H "$J" -H "$A" -d '{"project_key":"ALPHA","sprint_id":12,"as_of":"2026-12-01"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["report_id"])')
echo "report $RID"
s(){ python3 -c 'import sys,json; d=json.load(sys.stdin); print({k:d[k] for k in ("status","version","reviewer_id","sent_at","detail") if k in d})'; }
echo "send while draft:"; curl -s -w ' HTTP %{http_code}\n' -X POST $B/reports/$RID/send -H "$A"
echo "submit:"; curl -s -X POST $B/reports/$RID/submit -H "$J" -H "$A" -d '{"version":1}' | s
echo "send while awaiting_review:"; curl -s -w ' HTTP %{http_code}\n' -X POST $B/reports/$RID/send -H "$A"
echo "BETA PM reads it:"; curl -s -w ' HTTP %{http_code}\n' $B/reports/$RID -H "$BB"
echo "approve:"; curl -s -X POST $B/reports/$RID/approve -H "$J" -H "$A" -d '{"version":1}' | s
echo "send:"; curl -s -X POST $B/reports/$RID/send -H "$A" | s
echo "audit:"; curl -s $B/reports/$RID/audit -H "$A" | python3 -c 'import sys,json; [print(a["action"],a["actor"],a["from_status"],"->",a["to_status"],"v%d"%a["version"],a["detail"]) for a in json.load(sys.stdin)]'
