#!/bin/bash
# Raw HTR over many computus manuscripts, several workers per GPU.
#
# CPU-bound pipeline: prefer l40s (high CPU/GPU ratio). Override partition/GRES if needed.
#
# Submit:
#   LIST=/ocean/.../computus_restage.tsv sbatch scripts/bridges_computus_multi.sbatch
#   LIST=/ocean/.../computus_restage_retry.tsv WORKERS=4 sbatch scripts/bridges_computus_multi.sbatch
#
#SBATCH -J computus-raw
#SBATCH -p GPU-shared
#SBATCH --gres=gpu:l40s-48:1
#SBATCH -N 1
#SBATCH --cpus-per-task=20
#SBATCH -t 36:00:00
#SBATCH -A hum260002p
#SBATCH -o /ocean/projects/hum260002p/sstrickland/computus_htr_jobs/logs/%x-%j.out

set -uo pipefail

export JOBS_ROOT="${JOBS_ROOT:-/ocean/projects/hum260002p/sstrickland/computus_htr_jobs}"
export SRC="${SRC:-/ocean/projects/hum260002p/sstrickland/transcriber-shell/src}"
LIST="${LIST:-/ocean/projects/hum260002p/sstrickland/computus_restage.tsv}"
WORKERS="${WORKERS:-8}"
WORKER_SCRIPT="${WORKER_SCRIPT:-/ocean/projects/hum260002p/sstrickland/computus_worker.sh}"

mkdir -p "$JOBS_ROOT/logs"
module load anaconda3 2>/dev/null || true
# shellcheck disable=SC1091
source "$SRC/scripts/bridges_kraken_activate.sh"
bash "$SRC/scripts/bridges_fix_kraken_numpy.sh" 2>/dev/null || true

export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONPATH="$SRC${PYTHONPATH:+:$PYTHONPATH}"
export TRANSCRIBER_SHELL_DOCUMENT_TYPES_DIR="$SRC/scripts/latin_ms/document_types"
export TRANSCRIBER_SHELL_AUTO_EFFICIENCY=0
export TRANSCRIBER_SHELL_KRAKEN_HTR_MODEL_PATH="$SRC/gm-htr-r7-full_best.mlmodel"
export TRANSCRIBER_SHELL_KRAKEN_MODEL_PATH="$SRC/gm-seg.mlmodel"

nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
echo "workers=$WORKERS cpus=$SLURM_CPUS_PER_TASK list=$LIST"
[ -f "$LIST" ] || { echo "ERROR: missing LIST=$LIST" >&2; exit 1; }
[ -x "$WORKER_SCRIPT" ] || { echo "ERROR: missing worker $WORKER_SCRIPT" >&2; exit 1; }

T0=$(date +%s)
cut -f1 "$LIST" | xargs -P "$WORKERS" -I{} bash "$WORKER_SCRIPT" {}
T1=$(date +%s)

PAGES=$(awk -F'\t' '{s+=$2} END{print s+0}' "$LIST")
YAML=$(cut -f1 "$LIST" | while read -r j; do
  find "$JOBS_ROOT/$j/03_artifacts_2500" -name '*_transcription.yaml' 2>/dev/null | wc -l
done | awk '{s+=$1} END{print s+0}')
E=$((T1-T0))
echo "=== SUMMARY ==="
echo "  elapsed=${E}s pages_listed=$PAGES yaml=$YAML workers=$WORKERS list=$LIST"
if [ "$YAML" -gt 0 ]; then
  awk -v e=$E -v y=$YAML 'BEGIN{printf "  sec/yaml=%.2f\n", e/y}'
fi
