#!/usr/bin/env bash
# Sequential r7 raw-HTR of leftover pages. Skips print dumps and short
# clat_N slugs when a clat_N_* sibling exists.
set -euo pipefail

JOBS="${JOBS:-/mnt/constantinople/seth/latin-ms-workspace/jobs}"
CTRL="${CTRL:-/mnt/constantinople/seth/latin-ms-workspace/jobs_control_noncomputus}"
TS="${TSHELL:-/mnt/constantinople/seth/Projects/transcription-shell}"
VENV="${VENV:-/mnt/constantinople/seth/.venv-kraken}"
PY="$VENV/bin/python"
LOGDIR="${LOGDIR:-/mnt/constantinople/seth/latin-ms-workspace/logs/htr_leftovers}"
QUEUE="$LOGDIR/queue.tsv"
LOG="$LOGDIR/supervisor.log"
mkdir -p "$LOGDIR"

export TRANSCRIBER_SHELL_KRAKEN_HTR_MODEL_PATH="${TRANSCRIBER_SHELL_KRAKEN_HTR_MODEL_PATH:-$HOME/src/gm-htr-r7-full_best.mlmodel}"
export TRANSCRIBER_SHELL_KRAKEN_MODEL_PATH="${TRANSCRIBER_SHELL_KRAKEN_MODEL_PATH:-$HOME/src/gm-seg.mlmodel}"

log() { echo "[htr-left $(date -Iseconds)] $*" | tee -a "$LOG"; }

"$PY" - "$JOBS" "$CTRL" "$QUEUE" <<'PY'
import os, sys
from pathlib import Path

jobs_root, ctrl_root, out = map(Path, sys.argv[1:])
IMG = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}

def n1(d, pred):
    if not d.is_dir():
        return 0
    n = 0
    with os.scandir(d) as it:
        for e in it:
            if e.is_file() and pred(e.name):
                n += 1
    return n

def nyaml(d):
    n = 0
    if not d.is_dir():
        return 0
    with os.scandir(d) as it:
        for e in it:
            if e.is_file() and e.name.endswith("_transcription.yaml"):
                n += 1
            elif e.is_dir():
                try:
                    with os.scandir(e.path) as it2:
                        for e2 in it2:
                            if e2.is_file() and e2.name.endswith("_transcription.yaml"):
                                n += 1
                except OSError:
                    pass
    return n

rows = []
for root in (jobs_root, ctrl_root):
    if not root.is_dir():
        continue
    names = {p.name for p in root.iterdir() if p.is_dir()}
    for job in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        st = job / "status"
        marks = {e.name for e in os.scandir(st)} if st.is_dir() else set()
        if "skip_print_dump" in marks:
            continue
        name = job.name
        if name.startswith("clat_") and "_" not in name[5:]:
            # clat_9 / clat_519 style short slug — skip if a long sibling exists
            pref = name + "_"
            if any(n.startswith(pref) for n in names):
                continue
        if name in {"clat_9", "clat_519"}:
            continue
        imgs = n1(job / "01_pages_2500", lambda f: Path(f).suffix.lower() in IMG)
        if imgs < 10:
            continue
        yml = nyaml(job / "03_artifacts_2500")
        if yml < 10:
            continue
        left = imgs - yml
        if left < 8:
            continue
        rows.append((str(job), name, imgs, yml, left))

rows.sort(key=lambda r: -r[4])
out.write_text("".join(f"{p}\t{n}\t{i}\t{y}\t{l}\n" for p,n,i,y,l in rows), encoding="utf-8")
print(f"queued {len(rows)} jobs leftover_pages={sum(r[4] for r in rows)}")
for r in rows[:20]:
    print(f"  {r[1]:55s} img={r[2]:4d} yml={r[3]:4d} left={r[4]:4d}")
PY

n=$(wc -l < "$QUEUE" | tr -d ' ')
log "queue $n jobs → $QUEUE"
[[ "$n" -gt 0 ]] || { log "empty queue"; exit 0; }

watcher_alive() {
  local f="$1/status/watch_transcribe.pid" p
  [[ -f "$f" ]] || return 1
  p=$(tr -d '[:space:]' < "$f")
  [[ -n "$p" && "$p" =~ ^[0-9]+$ ]] || return 1
  kill -0 "$p" 2>/dev/null || return 1
}

start_one() {
  local job="$1" id
  id=$(basename "$job")
  mkdir -p "$job"/{logs,status,scripts,01_pages_2500,03_artifacts_2500,transcription_batches}
  cp -f "$TS/scripts/remote_stream_watch_transcribe.py" "$job/scripts/"
  cp -f "$TS/scripts/computus/htr_watch_policy.py" "$job/scripts/"
  rm -f "$job/status/htr.INCOMPLETE" "$job/status/watch_transcribe.pid"
  # Leftover pages were marked .failed by earlier batches; retry them.
  if [[ -d "$job/03_artifacts_2500" ]]; then
    find "$job/03_artifacts_2500" -name ".failed" -delete
  fi
  rm -rf "$job/status/attempts"
  nohup env \
    STREAM_JOB_DIR="$job" \
    STREAM_DOC_TYPE=computus_medieval_latin \
    STREAM_LLM_MODE=off \
    STREAM_HTR_COMBINATION=kraken_htr \
    STREAM_BATCH_SIZE=4 \
    STREAM_IDLE_LIMIT=20 \
    STREAM_BATCH_TIMEOUT=1200 \
    STREAM_EXPAND=0 \
    STREAM_CONTINUE_ON_LINEATION_FAILURE=0 \
    STREAM_TRANSCRIPTION_SHELL_ROOT="$TS" \
    STREAM_TRANSCRIPTION_SHELL_VENV="$VENV" \
    EXPAND_DIPLOMATIC_ENABLED=0 \
    TRANSCRIBER_SHELL_EXPAND_DIPLOMATIC=0 \
    TRANSCRIBER_SHELL_REQUIRE_HTR_BEFORE_LLM=1 \
    TRANSCRIBER_SHELL_HTR_PARALLEL=0 \
    TRANSCRIBER_SHELL_LLM_MODE=off \
    TRANSCRIBER_SHELL_HTR_COMBINATION=kraken_htr \
    TRANSCRIBER_SHELL_KRAKEN_HTR_MODEL_PATH="$TRANSCRIBER_SHELL_KRAKEN_HTR_MODEL_PATH" \
    TRANSCRIBER_SHELL_KRAKEN_MODEL_PATH="$TRANSCRIBER_SHELL_KRAKEN_MODEL_PATH" \
    "$PY" "$job/scripts/remote_stream_watch_transcribe.py" \
    >> "$job/logs/watch_transcribe.nohup.log" 2>&1 &
  echo $! > "$job/status/watch_transcribe.pid"
  log "STARTED $id pid=$!"
}

# Make sure the kraken venv can invoke the CLI (this venv has kraken, not the package).
if [[ ! -x "$VENV/bin/transcriber-shell" ]]; then
  cat > "$VENV/bin/transcriber-shell" <<EOF
#!$PY
import sys
sys.path.insert(0, "$TS/src")
from transcriber_shell.cli import main
if __name__ == "__main__":
    raise SystemExit(main())
EOF
  chmod +x "$VENV/bin/transcriber-shell"
fi

i=0
while IFS=$'\t' read -r job name imgs yml left; do
  [[ -z "$job" ]] && continue
  i=$((i+1))
  log "NEXT $i/$n $name left=$left img=$imgs yml=$yml"
  start_one "$job"
  sleep 2
  if ! watcher_alive "$job"; then
    log "WATCHER EXITED $name"
    continue
  fi
  while watcher_alive "$job"; do
    sleep 30
  done
  log "DONE $name"
done < "$QUEUE"
log "all leftovers finished"
