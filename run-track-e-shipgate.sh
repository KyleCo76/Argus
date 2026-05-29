#!/usr/bin/env bash
# run-track-e-shipgate.sh — §12.4 DAEMON-LEVEL EXECUTED security ship-gate runner.
#
# Boots the REAL artemis daemon (prologue reused from run-track-d-e2e.sh:
# isolated temp roots, de537ac ensure_hmac_key honors ARTEMIS_HMAC_KEY_PATH —
# no /etc, no sudo; readiness poll; LC-T34 teardown parity), then runs the
# DAEMON-LEVEL EXECUTED security evidence suites against the booted daemon:
#
#   SUITE 1 — e2e_security_test.py: ITEM 1 zero-key (real ctl subprocess) +
#             ITEM 2 HMAC CallerContext (real RouterGate THROUGH aggregator
#             dispatch) + boot-wiring secondary proof.
#   SUITE 2 — e2e_security_meta_test.py: TEETH meta-tests (mutation-prove).
#
# The booted daemon proves the daemon-level posture (it comes up with the REAL
# Phase-E RouterGate wired — server.py:300-303); the in-suite tests EXECUTE the
# enforcement paths. The booted daemon's DB is also available for ad-hoc probes.
#
# Usage:   bash run-track-e-shipgate.sh
# Exit:    0 = all GREEN; non-zero = a suite failed or the daemon would not boot.
set -u

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$REPO_ROOT/.venv/bin/python"

# --- isolated temp root (LC-T34 teardown parity) ----------------------------
ROOT="$(mktemp -d /tmp/argus-tracke-shipgate.XXXXXX)"
mkdir -p "$ROOT/data" "$ROOT/config" "$ROOT/sock" "$ROOT/empty-plugins"

PORT="$("$PY" -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1]);s.close()")"
DB_PATH="$ROOT/data/artemis.db"
LOG="$ROOT/daemon.log"
DPID=""

# gate-1 BULLETPROOF fleet-config guard: snapshot ~/.claude/settings.json + restore
# it in teardown — guarantees the run leaves the LIVE fleet settings byte-identical
# even if the daemon's Phase-5 statusline augment (or a direct pytest run without
# ARTEMIS_SETTINGS_PATH) mutates it. (V4 daemon item: statusline-augment target
# should be fully env-isolatable; until then this guard makes the runner safe.)
_FLEET_SETTINGS="$HOME/.claude/settings.json"
_FLEET_BAK="$(mktemp /tmp/fleet-settings-bak.XXXXXX)"
cp "$_FLEET_SETTINGS" "$_FLEET_BAK" 2>/dev/null || true

teardown() {
    echo "[track-e] teardown: SIGTERM daemon (pid=$DPID) -> graceful -> SIGKILL fallback -> rm root"
    if [ -n "$DPID" ] && kill -0 "$DPID" 2>/dev/null; then
        kill -TERM "$DPID" 2>/dev/null
        local sdeadline=$((SECONDS+15))
        while [ "$SECONDS" -lt "$sdeadline" ] && kill -0 "$DPID" 2>/dev/null; do sleep 1; done
        if kill -0 "$DPID" 2>/dev/null; then
            echo "[track-e] daemon lingered past SIGTERM -> SIGKILL"
            kill -KILL "$DPID" 2>/dev/null
        fi
    fi
    if [ -f "$_FLEET_BAK" ]; then
        cp "$_FLEET_BAK" "$_FLEET_SETTINGS" 2>/dev/null || true
        rm -f "$_FLEET_BAK"
    fi
    rm -rf "$ROOT"
}
trap teardown EXIT

export ARTEMIS_DATA_DIR="$ROOT/data"
export ARTEMIS_CONFIG_DIR="$ROOT/config"
export ARTEMIS_HMAC_KEY_PATH="$ROOT/hmac.key"
export ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE="$ROOT/sock/{plugin_name}/control.sock"
export ARTEMIS_PLUGINS_DIR="$ROOT/empty-plugins"
export ARTEMIS_PORT="$PORT"
# gate-1 ISOLATION: never mutate the live fleet settings.json (secrets stripped).
"$PY" -c "import json,os; p=os.path.expanduser('~/.claude/settings.json'); d=json.load(open(p)); d.get('env',{}).pop('GITHUB_PERSONAL_ACCESS_TOKEN',None); json.dump(d, open(os.path.join('$ROOT','settings.json'),'w'))" 2>/dev/null || echo '{}' > "$ROOT/settings.json"
export ARTEMIS_SETTINGS_PATH="$ROOT/settings.json"

echo "[track-e] booting daemon: port=$PORT root=$ROOT"
( cd "$REPO_ROOT" && "$PY" -m artemis.daemon.server ) > "$LOG" 2>&1 &
DPID=$!

# --- readiness poll with OUTER timeout (banked until-loop-stall hazard) ------
READY=0
deadline=$((SECONDS+45))
while [ "$SECONDS" -lt "$deadline" ]; do
    if "$PY" -c "import socket,sys;s=socket.socket();s.settimeout(0.5);sys.exit(0 if s.connect_ex(('127.0.0.1',$PORT))==0 else 1)"; then
        if grep -q "Application startup complete\|sd_notify(READY=1) sent" "$LOG"; then
            READY=1; break
        fi
    fi
    if ! kill -0 "$DPID" 2>/dev/null; then
        echo "[track-e] FATAL: daemon process died during startup"; break
    fi
    sleep 1
done

if [ "$READY" -ne 1 ]; then
    echo "[track-e] FATAL: daemon not ready within timeout. Error lines:"
    grep -i "error\|traceback\|exception\|failed" "$LOG" | tail -25
    echo "[track-e] --- log tail ---"; tail -25 "$LOG"
    exit 2
fi
echo "[track-e] daemon READY on 127.0.0.1:$PORT"

# Boot-wiring evidence: the daemon log records the REAL Phase-E RouterGate wiring.
echo "[track-e] boot-wiring log lines (Phase E permissions):"
grep -i "Phase E permissions wired\|HMAC key loaded" "$LOG" | tail -3

# --- run the suites against the booted daemon --------------------------------
export ARTEMIS_E2E_DAEMON=1
export ARTEMIS_E2E_DAEMON_URL="http://127.0.0.1:$PORT"
export ARTEMIS_E2E_DAEMON_DB="$DB_PATH"

set +e
echo "[track-e] === SUITE 1: §12.4 DAEMON-LEVEL EXECUTED security (zero-key + HMAC) ==="
( cd "$REPO_ROOT" && "$PY" -m pytest artemis/daemon/e2e_security_test.py -v )
RC1=$?

echo "[track-e] === SUITE 2: TEETH meta-tests (mutation-prove) ==="
( cd "$REPO_ROOT" && "$PY" -m pytest artemis/daemon/e2e_security_meta_test.py -v )
RC2=$?
set -e

echo "[track-e] results: security=$RC1 teeth=$RC2"
if [ "$RC1" -ne 0 ] || [ "$RC2" -ne 0 ]; then
    echo "[track-e] FAIL"
    exit 1
fi
echo "[track-e] ALL GREEN"
