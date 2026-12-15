#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd -P)"
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
unset PYTHONOPTIMIZE
PYTHON_BIN="${AUDIT_PYTHON:-$ROOT/../DN_SCA_TUS_open_source/.venv/bin/python}"
if ! test -x "$PYTHON_BIN"; then PYTHON_BIN="$(command -v python3)"; fi
exec "$PYTHON_BIN" -B tests/reproduce.py "$@"
