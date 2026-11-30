#!/bin/bash
set -euo pipefail
ROOT="${SMARTBIN_ROOT:-$(cd "$(dirname "$0")/../.." && pwd -P)}"
PYTHON="${SMARTBIN_PYTHON:-python3}"
DB="${SMARTBIN_INPUT_DB:?Set SMARTBIN_INPUT_DB to a complete stored-history SQLite database}"
WORKERS="${SMARTBIN_WORKERS:-${SLURM_CPUS_PER_TASK:-1}}"
OUTPUT="${SMARTBIN_OUTPUT:-$ROOT/.runtime/hpc/results}"
SCRATCH="${SMARTBIN_SCRATCH:-${SLURM_TMPDIR:-${TMPDIR:-}}}"
[ -n "$SCRATCH" ] || { printf 'Set SMARTBIN_SCRATCH to an approved node-local scratch directory.\n' >&2; exit 1; }
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cd "$ROOT/history"
"$PYTHON" -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ is required"'
args=(models --profile hpc --db "$DB" --output "$OUTPUT" --workers "$WORKERS" --scratch "$SCRATCH")
if [ -n "${SMARTBIN_ADAPTER:-}" ]; then args+=(--adapter "$SMARTBIN_ADAPTER"); fi
if [ -n "${SMARTBIN_PARTITION:-}" ]; then args+=(--partition "$SMARTBIN_PARTITION"); fi
if [ -n "${SMARTBIN_SINCE:-}" ]; then args+=(--since "$SMARTBIN_SINCE"); fi
if [ -n "${SMARTBIN_UNTIL:-}" ]; then args+=(--until "$SMARTBIN_UNTIL"); fi
exec "$PYTHON" -m twin_history.scale "${args[@]}"
