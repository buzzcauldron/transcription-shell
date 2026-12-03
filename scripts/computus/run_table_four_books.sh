#!/usr/bin/env bash
# DocLay + grid pass on the four calibration books.
# Grid is recorded; is_table is DocLay-only (--doclay-only) so CSG 349
# is not auto-called a table book by the over-firing ruling heuristic.
set -euo pipefail

PY="${DOCLAY_PY:-/mnt/constantinople/seth/.venv-kraken/bin/python}"
TSHELL="${TSHELL:-/mnt/constantinople/seth/Projects/transcription-shell}"
JOBS="${JOBS:-/mnt/constantinople/seth/latin-ms-workspace/jobs}"
CTRL="${CTRL:-/mnt/constantinople/seth/latin-ms-workspace/jobs_control_noncomputus}"
OUTDIR="${OUTDIR:-/mnt/constantinople/seth/Projects/medieval-proof/experiments/computus_vs_control/results_2026-09-16}"
DEVICE="${DEVICE:-0}"
WEIGHTS="${WEIGHTS:-/mnt/constantinople/seth/layout_training/doclayout_yolo_docstructbench_imgsz1024.pt}"
export TRANSCRIBER_SHELL_FIGURE_MODEL="$WEIGHTS"

mkdir -p "$OUTDIR"
cd "$TSHELL"

score() {
  local slug="$1" job="$2"
  local out="$OUTDIR/table_pages_${slug}.tsv"
  echo "===== $slug ====="
  echo "job=$job"
  if [[ ! -d "$job" ]]; then
    echo "MISSING job dir: $job" >&2
    return 1
  fi
  "$PY" scripts/computus/score_table_pages.py \
    --job "$job" \
    --out "$out" \
    --doclay \
    --doclay-only \
    --device "$DEVICE" \
    --weights "$WEIGHTS"
}

score blb_aug_perg_229          "$JOBS/blb_aug_perg_229_cod"
score csg_0349                  "$CTRL/ctrl_csg_0349"
score cccc_422                  "$JOBS/clat_519_cambridge_corpus_christi_college_library"
score pal_lat_495               "$JOBS/clat_525_vatican_biblioteca_apostolica_vaticana_4"

echo "===== four-book pass done ====="
ls -l "$OUTDIR"/table_pages_{blb_aug_perg_229,csg_0349,cccc_422,pal_lat_495}.tsv
