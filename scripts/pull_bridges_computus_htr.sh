#!/usr/bin/env bash
# Pull Bridges computus HTR artifacts into akdeniz job dirs.
#
# Reads a TSV of job_id<TAB>pages (same format as computus_restage.tsv).
# Syncs 01_pages_2500, 03_artifacts_2500, status/, and logs/ for each job.
#
# Usage:
#   bash scripts/pull_bridges_computus_htr.sh
#   bash scripts/pull_bridges_computus_htr.sh --list /path/to/restage.tsv
#   bash scripts/pull_bridges_computus_htr.sh --jobs clat_607 clat_666
#
# Environment:
#   BRIDGES_RSYNC_HOST  default bridges2-dtn (PSC data transfer node)
#   BRIDGES_USER        default sstrickland
#   JOBS_ROOT           default /ocean/.../computus_htr_jobs
#   AKDENIZ_HOST        default akdeniz
#   AKDENIZ_JOBS        default /mnt/constantinople/seth/latin-ms-workspace/jobs
set -euo pipefail

BRIDGES_RSYNC_HOST="${BRIDGES_RSYNC_HOST:-bridges2-dtn}"
BRIDGES_USER="${BRIDGES_USER:-sstrickland}"
JOBS_ROOT="${JOBS_ROOT:-/ocean/projects/hum260002p/sstrickland/computus_htr_jobs}"
AKDENIZ_HOST="${AKDENIZ_HOST:-akdeniz}"
AKDENIZ_USER="${AKDENIZ_USER:-seth}"
AKDENIZ_JOBS="${AKDENIZ_JOBS:-/mnt/constantinople/seth/latin-ms-workspace/jobs}"
RESTAGE_LIST="${RESTAGE_LIST:-/ocean/projects/hum260002p/sstrickland/computus_restage.tsv}"

log() { echo "[pull-computus] $(date '+%F %T') $*"; }

LIST_FILE=""
JOB_IDS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --list)
      LIST_FILE="$2"
      shift 2
      ;;
    --jobs)
      shift
      while [[ $# -gt 0 && "$1" != --* ]]; do
        JOB_IDS+=("$1")
        shift
      done
      ;;
    *)
      echo "unknown arg: $1" >&2
      exit 1
      ;;
  esac
done

load_job_ids_from_stream() {
  JOB_IDS=()
  while IFS= read -r line; do
    [[ -n "$line" ]] && JOB_IDS+=("$line")
  done
}

load_job_ids() {
  if [[ ${#JOB_IDS[@]} -gt 0 ]]; then
    return 0
  fi
  if [[ -n "$LIST_FILE" && -f "$LIST_FILE" ]]; then
    load_job_ids_from_stream < <(awk -F'\t' 'NF && $1 !~ /^#/ {print $1}' "$LIST_FILE")
    return 0
  fi
  log "fetching job list from Bridges ($RESTAGE_LIST)"
  load_job_ids_from_stream < <(
    ssh -o BatchMode=yes -o ConnectTimeout=20 "${BRIDGES_USER}@${BRIDGES_RSYNC_HOST}" \
      "awk -F'\t' 'NF && \$1 !~ /^#/ {print \$1}' '$RESTAGE_LIST'"
  )
}

sync_job() {
  local jid="$1"
  local remote="${BRIDGES_USER}@${BRIDGES_RSYNC_HOST}:${JOBS_ROOT}/${jid}/"
  local dest="${AKDENIZ_JOBS}/${jid}/"
  log "sync $jid"
  ssh -o BatchMode=yes "${AKDENIZ_USER}@${AKDENIZ_HOST}" "mkdir -p '$dest'"
  # Pull from Bridges → akdeniz (akdeniz initiates rsync over DTN).
  ssh -o BatchMode=yes "${AKDENIZ_USER}@${AKDENIZ_HOST}" \
    "rsync -az --partial \
      --include='01_pages_2500/***' \
      --include='03_artifacts_2500/***' \
      --include='status/***' \
      --include='logs/***' \
      --exclude='00_sources_chunks/***' \
      --exclude='*' \
      '$remote' '$dest'" || {
      log "WARN: rsync failed for $jid"
      return 1
    }
}

load_job_ids
if [[ ${#JOB_IDS[@]} -eq 0 ]]; then
  log "no jobs to pull"
  exit 0
fi

log "pulling ${#JOB_IDS[@]} jobs → ${AKDENIZ_USER}@${AKDENIZ_HOST}:${AKDENIZ_JOBS}"
failed=0
for jid in "${JOB_IDS[@]}"; do
  sync_job "$jid" || failed=$((failed + 1))
done

log "done (${#JOB_IDS[@]} jobs, $failed failed)"
exit $(( failed > 0 ? 1 : 0 ))
