#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
tail -n 1 protocol.lock | sha256sum -c -
tail -n 1 field_plan.lock | sha256sum -c -
python3 -IB verify_positions.py
