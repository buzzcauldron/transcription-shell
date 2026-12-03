#!/usr/bin/env bash
# Raw HTR for ONE computus manuscript. Invoked in parallel by bridges_computus_multi.sbatch.
#
# Modelled on bridges_control_htr_job.sbatch: call transcriber_shell.cli.main() in
# process with --skip-successful so retries only touch missing pages.
set -uo pipefail

jid="$1"
JOBS_ROOT="${JOBS_ROOT:?}"
SRC="${SRC:?}"
job="$JOBS_ROOT/$jid"
PAGES="$job/01_pages_2500"
ART="$job/03_artifacts_2500"

mkdir -p "$ART" "$job/logs" "$job/status" "$PAGES"

n_staged=$(find "$PAGES" -maxdepth 1 -name '*.jpg' | wc -l | tr -d ' ')
if [ "$n_staged" -lt 10 ] && [ -d "$job/00_sources_chunks" ]; then
  JOB="$job" "${BRIDGES_PYTHON:-python3}" - <<'STAGE'
import os
from pathlib import Path
from PIL import Image

job = Path(os.environ["JOB"])
src, pages = job / "00_sources_chunks", job / "01_pages_2500"
pages.mkdir(parents=True, exist_ok=True)
MAX_EDGE, n = 2500, 0
for p in sorted(src.rglob("*.jpg")):
    dest = pages / p.name
    if dest.exists() and dest.stat().st_size > 0:
        continue
    try:
        with Image.open(p) as im:
            im = im.convert("RGB")
            w, h = im.size
            sc = min(1.0, MAX_EDGE / max(w, h))
            if sc < 1.0:
                im = im.resize((int(w * sc), int(h * sc)))
            tmp = dest.with_suffix(".tmp.jpg")
            im.save(tmp, "JPEG", quality=90)
            tmp.replace(dest)
        n += 1
    except Exception as e:
        print(f"  stage-skip {p.name}: {type(e).__name__}")
print(f"  staged {n} page(s)")
STAGE
fi

[ -d "$PAGES" ] || { echo "  SKIP $jid (no pages dir)"; exit 0; }

n_pages=$(find "$PAGES" -maxdepth 1 -name '*.jpg' | wc -l | tr -d ' ')
[ "$n_pages" -ge 10 ] || { echo "  SKIP $jid ($n_pages pages)"; exit 0; }

export TRANSCRIBER_SHELL_ARTIFACTS_DIR="$ART"
cd "$SRC" || exit 1
t0=$(date +%s)
"${BRIDGES_PYTHON:-python3}" - "$PAGES" "$job" <<'PY' >> "$job/logs/bridges_htr.log" 2>&1
import sys
from transcriber_shell.cli import main

pages, job = sys.argv[1], sys.argv[2]
sys.argv = [
    "transcriber-shell", "batch", pages,
    "--doc-type", "computus_medieval_latin",
    "--llm-mode", "off",
    "--htr-combination", "kraken_htr",
    "--lineation-backend", "kraken",
    "--skip-successful",
    "--continue-on-lineation-failure",
    "--batch-report", f"{job}/logs/transcription_report.json",
]
main()
PY
rc=$?
t1=$(date +%s)
y=$(find "$ART" -name '*_transcription.yaml' 2>/dev/null | wc -l | tr -d ' ')
if [ "$y" -gt 0 ]; then date -Iseconds > "$job/status/htr_bridges.DONE"; fi
echo "  done $jid pages=$n_pages yaml=$y rc=$rc secs=$((t1-t0))"
