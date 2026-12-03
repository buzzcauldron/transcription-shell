#!/usr/bin/env bash
# Wait for a Bridges computus-raw job to finish, then run post-restage finish.
#
# Usage:
#   bash scripts/bridges_computus_watch_and_finish.sh
#   bash scripts/bridges_computus_watch_and_finish.sh --job 44928112
#   bash scripts/bridges_computus_watch_and_finish.sh --pull-only   # skip retry submit
#
# Environment: same as bridges_computus_post_restage.sh
set -euo pipefail

SRC="$(cd "$(dirname "$0")/.." && pwd)"
BRIDGES_HOST="${BRIDGES_HOST:-bridges2}"
BRIDGES_USER="${BRIDGES_USER:-sstrickland}"
BRIDGES="${BRIDGES_USER}@${BRIDGES_HOST}"
POLL_SEC="${POLL_SEC:-300}"
JOB_ID=""
PULL_ONLY=0

log() { echo "[computus-watch] $(date -Iseconds) $*"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --job)       JOB_ID="$2"; shift 2 ;;
    --pull-only) PULL_ONLY=1; shift ;;
    --poll)      POLL_SEC="$2"; shift 2 ;;
    *) echo "unknown: $1" >&2; exit 1 ;;
  esac
done

wait_for_job() {
  local jid="$1"
  log "watching job $jid (poll ${POLL_SEC}s)"
  while true; do
    local state
    state=$(ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30 "$BRIDGES" \
      "squeue -j $jid -h -o '%T %M' 2>/dev/null" || echo "__SSH_FAIL__")
    if [[ "$state" == "__SSH_FAIL__" ]]; then
      log "  ssh failed — retrying in ${POLL_SEC}s"
      sleep "$POLL_SEC"
      continue
    fi
    if [[ -z "$state" ]]; then
      log "job $jid left queue"
      return 0
    fi
    log "  $jid $state"
    sleep "$POLL_SEC"
  done
}

wait_for_computus_raw() {
  log "watching any computus-raw job for $BRIDGES_USER"
  while true; do
    local line
    line=$(ssh -o BatchMode=yes -o ConnectTimeout=15 "$BRIDGES" \
      "squeue -u $BRIDGES_USER -h -o '%i %j %T %M' | awk '\$2 ~ /computus/ {print; exit}'" 2>/dev/null || true)
    if [[ -z "$line" ]]; then
      log "no computus job in queue"
      return 0
    fi
    log "  $line"
    sleep "$POLL_SEC"
  done
}

if [[ -n "$JOB_ID" ]]; then
  wait_for_job "$JOB_ID"
else
  wait_for_computus_raw
fi

if [[ "$PULL_ONLY" -eq 1 ]]; then
  bash "$SRC/scripts/bridges_computus_post_restage.sh" deploy
  bash "$SRC/scripts/bridges_computus_post_restage.sh" audit
  bash "$SRC/scripts/bridges_computus_post_restage.sh" pull
else
  bash "$SRC/scripts/bridges_computus_post_restage.sh" finish
fi

log "complete"
