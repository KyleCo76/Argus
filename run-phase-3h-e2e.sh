#!/bin/bash
# Phase-2 e2e live runner. Requires HERMES_BROKER_SECRET in env or as $1.
set -e
SECRET="${1:-${HERMES_BROKER_SECRET:?need HERMES_BROKER_SECRET (arg1 or env)}}"
URL="${HERMES_SERVER_URL:-http://127.0.0.1:9876/mcp}"
export HERMES_BROKER_SECRET="$SECRET" HERMES_SERVER_URL="$URL" HERMES_E2E_LIVE=1
cd /home/claude/Projects/kyle-projects/argus
.venv/bin/python -m pytest plugins/hermes/e2e_live_test.py -v -s --tb=short 2>&1 | tee /tmp/phase-3h-e2e-run.log
echo "Exit: $?"
