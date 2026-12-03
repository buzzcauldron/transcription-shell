#!/usr/bin/env bash
# Post-restage workflow for Bridges computus HTR:
#   audit gaps → build retry list → submit retry sbatch → pull YAML to akdeniz
#
# Run from Mac (SSHes to Bridges + akdeniz) or directly on a Bridges login node.
#
# Usage:
#   bash scripts/bridges_computus_post_restage.sh deploy
#   bash scripts/bridges_computus_post_restage.sh audit
#   bash scripts/bridges_computus_post_restage.sh build-retry
#   bash scripts/bridges_computus_post_restage.sh submit-retry [--workers N]
#   bash scripts/bridges_computus_post_restage.sh pull
#   bash scripts/bridges_computus_post_restage.sh finish [--no-submit] [--no-pull]
#
# Environment:
#   BRIDGES_HOST      default bridges2 (use bridges2-dtn from Mac for rsync)
#   BRIDGES_USER      default sstrickland
#   AKDENIZ_HOST      default akdeniz
#   JOBS_ROOT         default /ocean/.../computus_htr_jobs
#   RESTAGE_LIST      default /ocean/.../computus_restage.tsv
#   RETRY_LIST        default /ocean/.../computus_restage_retry.tsv
#   AKDENIZ_JOBS      default /mnt/constantinople/seth/latin-ms-workspace/jobs
set -euo pipefail

SRC="$(cd "$(dirname "$0")/.." && pwd)"
BRIDGES_HOST="${BRIDGES_HOST:-bridges2}"
BRIDGES_USER="${BRIDGES_USER:-sstrickland}"
BRIDGES="${BRIDGES_USER}@${BRIDGES_HOST}"
AKDENIZ_HOST="${AKDENIZ_HOST:-akdeniz}"
AKDENIZ_USER="${AKDENIZ_USER:-seth}"

JOBS_ROOT="${JOBS_ROOT:-/ocean/projects/hum260002p/sstrickland/computus_htr_jobs}"
BRIDGES_SRC="${BRIDGES_SRC:-/ocean/projects/hum260002p/sstrickland/transcriber-shell/src}"
RESTAGE_LIST="${RESTAGE_LIST:-/ocean/projects/hum260002p/sstrickland/computus_restage.tsv}"
RETRY_LIST="${RETRY_LIST:-/ocean/projects/hum260002p/sstrickland/computus_restage_retry.tsv}"
REPORT_JSON="${REPORT_JSON:-$JOBS_ROOT/logs/restage_audit.json}"
AKDENIZ_JOBS="${AKDENIZ_JOBS:-/mnt/constantinople/seth/latin-ms-workspace/jobs}"
WORKER_REMOTE="${WORKER_REMOTE:-/ocean/projects/hum260002p/sstrickland/computus_worker.sh}"
SBATCH_REMOTE="${SBATCH_REMOTE:-/ocean/projects/hum260002p/sstrickland/computus_multi.sbatch}"

log() { echo "[computus-post] $(date '+%F %T') $*"; }

bridges() {
  ssh -o BatchMode=yes -o ConnectTimeout=20 "$BRIDGES" "$@"
}

akdeniz() {
  ssh -o BatchMode=yes -o ConnectTimeout=20 "${AKDENIZ_USER}@${AKDENIZ_HOST}" "$@"
}

remote_write() {
  local remote_path="$1"
  local local_path="$2"
  bridges "cat > '$remote_path'" <"$local_path"
}

cmd_deploy() {
  log "deploy worker + sbatch to Bridges"
  bridges "mkdir -p '$JOBS_ROOT/logs' '$BRIDGES_SRC/scripts/computus'"
  remote_write "$WORKER_REMOTE" "$SRC/scripts/bridges_computus_worker.sh"
  remote_write "$SBATCH_REMOTE" "$SRC/scripts/bridges_computus_multi.sbatch"
  remote_write "$BRIDGES_SRC/scripts/computus/audit_bridges_htr_gaps.py" \
    "$SRC/scripts/computus/audit_bridges_htr_gaps.py"
  bridges "chmod +x '$WORKER_REMOTE' '$BRIDGES_SRC/scripts/computus/audit_bridges_htr_gaps.py'"
  log "deployed worker=$WORKER_REMOTE sbatch=$SBATCH_REMOTE"
}

cmd_audit() {
  log "audit restage jobs"
  bridges "python3 '$BRIDGES_SRC/scripts/computus/audit_bridges_htr_gaps.py' \
    --jobs-root '$JOBS_ROOT' \
    --list '$RESTAGE_LIST' \
    --write-report '$REPORT_JSON' \
    --write-retry '$RETRY_LIST'" || {
    rc=$?
    if [[ "$rc" -eq 2 ]]; then
      log "audit complete — gaps found (see retry list)"
      return 0
    fi
    return "$rc"
  }
}

cmd_build_retry() {
  cmd_audit
}

cmd_submit_retry() {
  local workers="${1:-4}"
  if ! bridges "test -s '$RETRY_LIST'"; then
    log "no retry list or empty — nothing to submit"
    return 0
  fi
  local n
  n="$(bridges "wc -l < '$RETRY_LIST' | tr -d ' '")"
  log "submitting retry sbatch ($n jobs, workers=$workers, list=$RETRY_LIST)"
  # SLURM does not inherit LIST=... WORKERS=... from the sbatch command line
  # unless --export is set. The previous retries silently used the default
  # full restage.tsv and walked all 36 manuscripts.
  bridges "cd '$BRIDGES_SRC' && sbatch -A hum260002p \
    --export=ALL,LIST='$RETRY_LIST',WORKERS='$workers',JOBS_ROOT='$JOBS_ROOT',SRC='$BRIDGES_SRC' \
    '$SBATCH_REMOTE'" \
    | tee /tmp/computus_retry_submit.txt
  log "submitted: $(cat /tmp/computus_retry_submit.txt)"
}

cmd_pull() {
  log "pull restage YAML from Bridges → akdeniz ($AKDENIZ_JOBS)"
  local list_local
  list_local="$(mktemp "${TMPDIR:-/tmp}/computus_restage.XXXXXXXX")"
  bridges "cat '$RESTAGE_LIST'" >"$list_local"
  bash "$SRC/scripts/pull_bridges_computus_htr.sh" --list "$list_local"
  rm -f "$list_local"
}

cmd_finish() {
  local do_submit=1 do_pull=1 workers=4
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --no-submit) do_submit=0 ;;
      --no-pull)   do_pull=0 ;;
      --workers)   workers="$2"; shift ;;
      *) echo "unknown: $1" >&2; exit 1 ;;
    esac
    shift
  done

  cmd_deploy
  cmd_audit
  if bridges "test -s '$RETRY_LIST'"; then
    if [[ "$do_submit" -eq 1 ]]; then
      cmd_submit_retry "$workers"
      log "retry submitted — run pull after it finishes:"
      log "  bash scripts/bridges_computus_post_restage.sh pull"
    else
      log "gaps remain; retry list at $RETRY_LIST (submit skipped)"
    fi
  else
    log "all jobs complete — no retry needed"
  fi
  if [[ "$do_pull" -eq 1 ]]; then
    cmd_pull
  fi
}

usage() {
  sed -n '2,20p' "$0"
}

main() {
  local cmd="${1:-}"
  shift || true
  case "$cmd" in
    deploy)       cmd_deploy ;;
    audit)        cmd_audit ;;
    build-retry)  cmd_build_retry ;;
    submit-retry) cmd_submit_retry "${1:-4}" ;;
    pull)         cmd_pull ;;
    finish)       cmd_finish "$@" ;;
    -h|--help|"") usage ;;
    *) echo "unknown command: $cmd" >&2; usage; exit 1 ;;
  esac
}

main "$@"
