#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
base="$PWD"
run="$(mktemp -d "$base/recheck_XXXXXXXX")"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
py=/root/.cache/dn-sca-tus-arm64/bin/python
cd selected
"$py" ../probe08.py "$run/primary" | tee "$run/primary.log"
"$py" ../boundaries08.py "$run/controls" | tee "$run/controls.log"
cmp "$run/primary/findings.json" ../run01/findings.json
cmp "$run/controls/findings.json" ../run02/findings.json
printf 'DETERMINISTIC OBSERVATIONS MATCHED %s\n' "$run"
