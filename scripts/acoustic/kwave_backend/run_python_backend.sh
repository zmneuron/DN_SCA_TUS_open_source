#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
PYTHON="${PYTHON:-$HOME/.cache/dn-sca-tus-kwave-runtime/bin/python}"
SOURCE="$ROOT/research/kwave_runtime/source/k-wave-python"
LOG_DIR="$ROOT/research/kwave_runtime/logs"

mkdir -p "$LOG_DIR"
"$PYTHON" "$ROOT/scripts/acoustic/kwave_backend/prepare_python_backend.py" \
  2>&1 | tee "$LOG_DIR/03_prepare_python_backend.log"

export PYTHONPATH="$SOURCE${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-8}"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-8}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-8}"
timeout 90s "$PYTHON" -u "$ROOT/scripts/acoustic/kwave_backend/run_uniform_medium_smoke.py" \
  2>&1 | tee "$LOG_DIR/04_uniform_medium_python_cpu.log"
