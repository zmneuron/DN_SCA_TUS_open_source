#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
for script in provenance endpoints streams movies figures_audit history parent_check; do
  python3 -B "$script.py"
done
