#!/usr/bin/env bash
# run-track-d-e2e.sh — Track D cross-phase daemon-integration E2E runner.
#
# Boots the REAL artemis daemon (no live Hermes, no CC spawns), runs the
# HTTP-against-booted-daemon assertions (the hook->daemon end-to-end proof) plus
# the in-process cross-phase assertions + their TEETH meta-tests, then tears the
# daemon + temp root down with LC-T34 parity.
#
# Usage:   bash run-track-d-e2e.sh
# Exit:    0 = all GREEN; non-zero = a suite failed or the daemon would not boot.
#
# ---------------------------------------------------------------------------
# BOOT RECIPE (empirically verified 2026-05-29)
# ---------------------------------------------------------------------------
#   Command: .venv/bin/python -m artemis.daemon.server
#   Env (unique temp ROOT per run):
#     ARTEMIS_DATA_DIR=$ROOT/data            -> $ROOT/data/artemis.db (auto-migrated)
#     ARTEMIS_CONFIG_DIR=$ROOT/config        (~/.artemis YAML override; optional)
#     ARTEMIS_CONTROL_SOCK_PATH_TEMPLATE=$ROOT/sock/{plugin_name}/control.sock
#     ARTEMIS_PLUGINS_DIR=$ROOT/empty-plugins   (EMPTY -> core boots WITHOUT plugins;
#                                                with Hermes DOWN the hermes/lethe/
#                                                workforce subprocesses crash + race the
#                                                closing loop and FAIL the boot.)
#     ARTEMIS_PORT=<free port>
#
#   HMAC-key host fixture (FINDING): server.py:246 calls ensure_hmac_key() with NO
#   argument, so it ALWAYS targets /etc/artemis/hmac.key and ignores
#   ARTEMIS_HMAC_KEY_PATH (only load_hmac_key honors that env var). server.py is
#   owned by TL-Argus and is NOT modified here. So this runner ensures a stable
#   /etc/artemis/hmac.key (mode 0400, owned by the daemon user) exists ONCE; with
#   the file present, ensure_hmac_key() no-ops (no /etc/artemis mkdir-perm crash)
#   and load_hmac_key() reads the same key. (Recommend TL-Argus pass the path to
#   ensure_hmac_key(load_hmac_key's effective path) so no host fixture is needed.)
set -u

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$REPO_ROOT/.venv/bin/python"
# HMAC key: post de537ac, ensure_hmac_key honors ARTEMIS_HMAC_KEY_PATH (symmetric with
# load_hmac_key) — the daemon generates the key at a temp path; NO /etc/artemis, NO sudo.

# --- isolated temp root (LC-T34 teardown parity) ----------------------------
ROOT="$(mktemp -d /tmp/argus-trackd-e2e.XXXXXX)"
mkdir -p "$ROOT/data" "$ROOT/config" "$ROOT/sock" "$ROOT/empty-plugins"

PORT="$("$PY" -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1]);s.close()")"
DB_PATH="$ROOT/data/artemis.db"
LOG="$ROOT/daemon.log"
DPID=""

teardown() {
    echo "[track-d] teardown: SIGTERM daemon (pid=$DPID) -> graceful -> SIGKILL fallback -> rm root"
    if [ -n "$DPID" ] && kill -0 "$DPID" 2>/dev/null; then
        kill -TERM "$DPID" 2>/dev/null
        # graceful-shutdown wait with an OUTER timeout (banked until-loop-stall hazard)
        local sdeadline=$((SECONDS+15))
        while [ "$SECONDS" -lt "$sdeadline" ] && kill -0 "$DPID" 2>/dev/null; do sleep 1; done
        if kill -0 "$DPID" 2>/dev/null; then
            echo "[track-d] daemon lingered past SIGTERM -> SIGKILL"
            kill -KILL "$DPID" 2>/dev/null
        fi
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
# gate-1 (TL-HP) ISOLATION: the Phase-5 statusline augment + Phase-B drift re-inject
# REWRITE ARTEMIS_SETTINGS_PATH (default ~/.claude/settings.json = the LIVE fleet config).
# Point it at a temp copy (secrets stripped) so a test boot NEVER mutates fleet settings.
"$PY" -c "import json,os; p=os.path.expanduser('~/.claude/settings.json'); d=json.load(open(p)); d.get('env',{}).pop('GITHUB_PERSONAL_ACCESS_TOKEN',None); json.dump(d, open(os.path.join('$ROOT','settings.json'),'w'))" 2>/dev/null || echo '{}' > "$ROOT/settings.json"
export ARTEMIS_SETTINGS_PATH="$ROOT/settings.json"

echo "[track-d] booting daemon: port=$PORT root=$ROOT"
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
        echo "[track-d] FATAL: daemon process died during startup"; break
    fi
    sleep 1
done

if [ "$READY" -ne 1 ]; then
    echo "[track-d] FATAL: daemon not ready within timeout. Error lines:"
    grep -i "error\|traceback\|exception\|failed" "$LOG" | tail -25
    echo "[track-d] --- log tail ---"; tail -25 "$LOG"
    exit 2
fi
echo "[track-d] daemon READY on 127.0.0.1:$PORT"

# --- run the suites ----------------------------------------------------------
export ARTEMIS_E2E_DAEMON=1
export ARTEMIS_E2E_DAEMON_URL="http://127.0.0.1:$PORT"
export ARTEMIS_E2E_DAEMON_DB="$DB_PATH"

set +e
echo "[track-d] === SUITE 1: Track D cross-phase e2e (HTTP + in-process) ==="
( cd "$REPO_ROOT" && "$PY" -m pytest artemis/daemon/e2e_cross_phase_test.py -v )
RC1=$?

echo "[track-d] === SUITE 2: Track D TEETH meta-tests ==="
( cd "$REPO_ROOT" && "$PY" -m pytest artemis/daemon/e2e_cross_phase_meta_test.py -q )
RC2=$?

echo "[track-d] === SUITE 3: Hermes messaging-seam integration (REUSE, already-GREEN) ==="
( cd "$REPO_ROOT" && "$PY" -m pytest plugins/hermes/integration_test.py -q )
RC3=$?
set -e

echo "[track-d] results: cross_phase=$RC1 meta=$RC2 hermes_seam=$RC3"
if [ "$RC1" -ne 0 ] || [ "$RC2" -ne 0 ] || [ "$RC3" -ne 0 ]; then
    echo "[track-d] FAIL"
    exit 1
fi
echo "[track-d] ALL GREEN"
