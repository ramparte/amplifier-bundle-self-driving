#!/usr/bin/env bash
# ==============================================================================
# Self-Driving Watchdog - Crash-recovery safety net for the orchestrator
#
# Monitors the orchestrator PID and restarts it if it dies.
# Ultra-thin: only watches, logs, and restarts. No decision-making.
#
# Usage: watchdog.sh <orchestrator_pid> <state_dir> <project_dir>
# ==============================================================================
set -euo pipefail

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MAX_RESTARTS=3
CHECK_INTERVAL=30         # seconds between PID checks
HEARTBEAT_STALE=600       # 10 minutes = heartbeat considered stale

# ---------------------------------------------------------------------------
# Argument validation
# ---------------------------------------------------------------------------
if [[ $# -ne 3 ]]; then
    echo "Usage: $0 <orchestrator_pid> <state_dir> <project_dir>" >&2
    exit 1
fi

PID="$1"
STATE_DIR="$2"
PROJECT_DIR="$3"

if [[ ! -d "$STATE_DIR" ]]; then
    echo "Error: state_dir '$STATE_DIR' does not exist." >&2
    exit 1
fi

if [[ ! -d "$PROJECT_DIR" ]]; then
    echo "Error: project_dir '$PROJECT_DIR' does not exist." >&2
    exit 1
fi

# ---------------------------------------------------------------------------
# Logging - everything goes to watchdog.log with ISO timestamps
# ---------------------------------------------------------------------------
log() {
    echo "[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] $*" >> "$STATE_DIR/watchdog.log"
}

# ---------------------------------------------------------------------------
# JSON helpers - jq with grep/sed fallback
# ---------------------------------------------------------------------------
read_json_field() {
    local file="$1" field="$2"
    if [[ ! -f "$file" ]]; then
        return 0
    fi
    if command -v jq &>/dev/null; then
        jq -r ".$field // empty" "$file" 2>/dev/null || true
    else
        grep -o "\"$field\"[[:space:]]*:[[:space:]]*\"[^\"]*\"" "$file" 2>/dev/null \
            | sed 's/.*: *"\(.*\)"/\1/' || true
    fi
}

update_json_field() {
    local file="$1" field="$2" value="$3"
    if [[ ! -f "$file" ]]; then
        log "WARNING: Cannot update $file - file does not exist."
        return 0
    fi
    if command -v jq &>/dev/null; then
        local tmp
        tmp=$(mktemp)
        jq --arg v "$value" ".$field = \$v" "$file" > "$tmp" 2>/dev/null && mv "$tmp" "$file"
    else
        # sed fallback: replace existing field value in-place
        sed -i "s/\"$field\"[[:space:]]*:[[:space:]]*\"[^\"]*\"/\"$field\": \"$value\"/" "$file" 2>/dev/null || true
    fi
}

increment_json_field() {
    local file="$1" field="$2"
    if [[ ! -f "$file" ]]; then
        return 0
    fi
    if command -v jq &>/dev/null; then
        local tmp
        tmp=$(mktemp)
        jq ".$field = (.$field // 0) + 1" "$file" > "$tmp" 2>/dev/null && mv "$tmp" "$file"
    else
        # Fallback: read current value, increment, write back
        local current
        current=$(grep -o "\"$field\"[[:space:]]*:[[:space:]]*[0-9]*" "$file" 2>/dev/null \
            | grep -o '[0-9]*$' || echo "0")
        local next=$(( current + 1 ))
        sed -i "s/\"$field\"[[:space:]]*:[[:space:]]*[0-9]*/\"$field\": $next/" "$file" 2>/dev/null || true
    fi
}

# ---------------------------------------------------------------------------
# Heartbeat age calculation
# ---------------------------------------------------------------------------
get_heartbeat_age() {
    local file="$1"
    local heartbeat
    heartbeat=$(read_json_field "$file" "last_heartbeat")

    if [[ -z "$heartbeat" ]]; then
        echo ""
        return 0
    fi

    local heartbeat_epoch now_epoch
    # GNU date: parse ISO timestamp to epoch
    heartbeat_epoch=$(date -d "$heartbeat" +%s 2>/dev/null) || {
        echo ""
        return 0
    }
    now_epoch=$(date +%s)
    echo $(( now_epoch - heartbeat_epoch ))
}

# ---------------------------------------------------------------------------
# Restart: launch a new orchestrator session
# ---------------------------------------------------------------------------
start_new_session() {
    local resume_context="You are the self-driving orchestrator resuming after a crash. Read self-driving-state/ for full context."
    local state_file="$STATE_DIR/orchestrator.json"

    cd "$PROJECT_DIR"
    amplifier run --bundle ./bundle.md "$resume_context" &
    local new_pid=$!

    # Update state with new PID and increment restart counter
    if [[ -f "$state_file" ]]; then
        update_json_field "$state_file" "pid" "$new_pid"
        increment_json_field "$state_file" "restarts"
    fi

    echo "$new_pid"
}

# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------
echo $$ > "$STATE_DIR/watchdog.pid"
restart_count=0

log "Watchdog started. Monitoring orchestrator PID $PID."
log "State dir: $STATE_DIR | Project dir: $PROJECT_DIR"
log "Max restarts: $MAX_RESTARTS | Check interval: ${CHECK_INTERVAL}s | Heartbeat stale: ${HEARTBEAT_STALE}s"

# ---------------------------------------------------------------------------
# Graceful shutdown on SIGTERM
# ---------------------------------------------------------------------------
trap 'log "Watchdog received SIGTERM, exiting."; exit 0' SIGTERM

# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
while true; do
    state_file="$STATE_DIR/orchestrator.json"

    # ------------------------------------------------------------------
    # 1. Check orchestrator status from state file
    # ------------------------------------------------------------------
    if [[ -f "$state_file" ]]; then
        status=$(read_json_field "$state_file" "status")

        case "$status" in
            complete|failed)
                log "Run finished with status: $status. Watchdog exiting."
                exit 0
                ;;
            handoff)
                log "Orchestrator handed off. Waiting for new instance."
                sleep "$CHECK_INTERVAL"
                continue
                ;;
        esac
    else
        log "WARNING: $state_file not found. Orchestrator may not have initialized yet."
    fi

    # ------------------------------------------------------------------
    # 2. Check if orchestrator PID is alive
    # ------------------------------------------------------------------
    if ! kill -0 "$PID" 2>/dev/null; then
        # PID is dead
        restart_count=$(( restart_count + 1 ))

        if [[ $restart_count -gt $MAX_RESTARTS ]]; then
            log "Max restarts ($MAX_RESTARTS) exceeded. Giving up."
            if [[ -f "$state_file" ]]; then
                update_json_field "$state_file" "status" "failed"
            fi
            exit 1
        fi

        log "Orchestrator (PID $PID) died. Restart $restart_count of $MAX_RESTARTS."

        new_pid=$(start_new_session)
        PID="$new_pid"

        log "New orchestrator started with PID $PID"
    else
        # PID is alive - check heartbeat freshness
        if [[ -f "$state_file" ]]; then
            heartbeat_age=$(get_heartbeat_age "$state_file")

            if [[ -n "$heartbeat_age" ]] && [[ "$heartbeat_age" -gt "$HEARTBEAT_STALE" ]]; then
                log "WARNING: Orchestrator alive but heartbeat stale (${heartbeat_age}s old)"
            fi
        fi
    fi

    # ------------------------------------------------------------------
    # 3. Sleep until next check
    # ------------------------------------------------------------------
    sleep "$CHECK_INTERVAL"
done
