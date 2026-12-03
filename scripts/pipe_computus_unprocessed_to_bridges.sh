#!/usr/bin/env bash
# Mac hop: newly acquired computus jobs akdeniz → Bridges DTN, then sbatch HTR.
#
# Acquire cannot run on Bridges GPU nodes. This watches akdeniz for jobs that
# now have images, copies pages to /ocean/.../computus_htr_jobs, and submits
# computus_multi.sbatch when the queue is idle.
#
#   bash scripts/pipe_computus_unprocessed_to_bridges.sh
set -u
LOG="${LOG:-/tmp/pipe_computus_bridges.log}"
SRC_JOBS="${SRC_JOBS:-/mnt/constantinople/seth/latin-ms-workspace/jobs}"
DEST="${DEST:-/ocean/projects/hum260002p/sstrickland/computus_htr_jobs}"
LIST="${LIST:-/ocean/projects/hum260002p/sstrickland/computus_unprocessed_feed.tsv}"
SRC_CODE="${SRC_CODE:-/ocean/projects/hum260002p/sstrickland/transcriber-shell/src}"
SBATCH="${SBATCH:-/ocean/projects/hum260002p/sstrickland/computus_multi.sbatch}"
POLL="${POLL:-300}"
MIN_IMAGES="${MIN_IMAGES:-10}"
SSH_OPTS=(-o BatchMode=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=4 -o ConnectTimeout=20)
RSYNC_SSH="ssh -o BatchMode=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=4 -o ConnectTimeout=20"

now() { date '+%F %T'; }
log() { echo "[pipe-computus $(now)] $*"; }

already_on_bridges() {
  ssh "${SSH_OPTS[@]}" bridges2 "test -d '$DEST/$1/01_pages_2500' -o -d '$DEST/$1/00_sources_chunks'"
}

htr_running() {
  ssh "${SSH_OPTS[@]}" bridges2 "squeue -u sstrickland -h -n computus-raw | grep -q ."
}

list_ready() {
  # shellcheck disable=SC2029
  ssh "${SSH_OPTS[@]}" akdeniz "python3 -" <<'PY'
import os
from pathlib import Path

JOBS = Path("/mnt/constantinople/seth/latin-ms-workspace/jobs")
DONE = {
    "htr.DONE", "transcribe.DONE", "htr_bridges.DONE",
    "pipeline.DONE", "htr.INCOMPLETE", "skip_print_dump",
}
IMG = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}

def nfiles(d):
    if not d.is_dir():
        return 0
    n = 0
    try:
        with os.scandir(d) as it:
            for e in it:
                if e.is_file() and Path(e.name).suffix.lower() in IMG:
                    n += 1
    except OSError:
        return 0
    return n

for name in sorted(p.name for p in JOBS.iterdir() if p.is_dir() and not p.name.startswith(".")):
    p = JOBS / name
    st = p / "status"
    markers = set()
    if st.is_dir():
        try:
            markers = {e.name for e in os.scandir(st)}
        except OSError:
            pass
    if markers & DONE:
        continue
    imgs = max(nfiles(p / "01_pages_2500"), nfiles(p / "00_sources_chunks"))
    if imgs < 10:
        continue
    # skip the four named MSS that already have transcription but no DONE stamp
    if name in {
        "oxford_sjc_17", "bav_pal_lat_1354", "bav_reg_lat_123", "bav_reg_lat_141_cu1",
    }:
        continue
    print(f"{name}\t{imgs}")
PY
}

sync_one() {
  local jid="$1"
  log "rsync $jid akdeniz → bridges2-dtn"
  ssh "${SSH_OPTS[@]}" bridges2 "mkdir -p '$DEST/$jid/01_pages_2500' '$DEST/$jid/00_sources_chunks' '$DEST/$jid/status' '$DEST/$jid/logs'"
  rsync -az --partial \
    --include='01_pages_2500/***' \
    --include='00_sources_chunks/***' \
    --include='status/' \
    --exclude='*' \
    -e "$RSYNC_SSH" \
    "akdeniz:$SRC_JOBS/$jid/" "bridges2-dtn:$DEST/$jid/" || return 1
  date -Iseconds | ssh "${SSH_OPTS[@]}" bridges2 "cat > '$DEST/$jid/status/htr_bridges.CLAIMED'"
}

append_list() {
  local jid="$1" n="$2"
  ssh "${SSH_OPTS[@]}" bridges2 "grep -qx '$jid	.*' '$LIST' 2>/dev/null || echo '$jid	$n' >> '$LIST'"
}

submit_if_idle() {
  if htr_running; then
    log "computus-raw already queued/running — not submitting"
    return 0
  fi
  local n
  n=$(ssh "${SSH_OPTS[@]}" bridges2 "test -s '$LIST' && wc -l < '$LIST' | tr -d ' ' || echo 0")
  if [[ "${n:-0}" -lt 1 ]]; then
    log "feed list empty — nothing to submit"
    return 0
  fi
  log "submit computus-raw LIST=$LIST jobs=$n"
  ssh "${SSH_OPTS[@]}" bridges2 "cd '$SRC_CODE' && sbatch -A hum260002p \
    --job-name=computus-raw \
    --export=ALL,LIST='$LIST',WORKERS=8,JOBS_ROOT='$DEST',SRC='$SRC_CODE' \
    '$SBATCH'"
}

exec >>"$LOG" 2>&1
log "==== start poll=${POLL}s ===="
ssh "${SSH_OPTS[@]}" bridges2 "mkdir -p '$DEST/logs'; : >> '$LIST'"

while true; do
  ready=$(list_ready || true)
  synced=0
  while IFS=$'\t' read -r jid n; do
    [[ -z "${jid:-}" ]] && continue
    if already_on_bridges "$jid"; then
      continue
    fi
    if sync_one "$jid"; then
      append_list "$jid" "$n"
      synced=$((synced+1))
      log "synced $jid pages=$n"
    else
      log "FAIL sync $jid"
    fi
  done <<< "$ready"
  log "tick synced_now=$synced"
  if [[ "$synced" -gt 0 ]]; then
    submit_if_idle || true
  fi
  sleep "$POLL"
done
