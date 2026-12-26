#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 BLIS_NUM_THREADS=1
export TMPDIR="$PWD" PYTHONDONTWRITEBYTECODE=1
destination="${1:-replay_$(date -u '+%Y%m%dT%H%M%S')}"
/root/.cache/dn-sca-tus-arm64/bin/python -I -S -B probe.py "$destination"
