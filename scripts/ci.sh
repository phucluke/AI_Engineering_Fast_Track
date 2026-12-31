#!/usr/bin/env bash
# Local stand-in for the Week 7 pipeline: lint -> tests -> safety -> image build.
set -euo pipefail
cd "$(dirname "$0")/.."
python scripts/lint.py
python scripts/smoke_test.py
pytest -q
python scripts/evaluate_security.py
if command -v docker >/dev/null 2>&1; then
  docker build -t delivery-assistant:w7 .
fi
echo "CI PASS"
