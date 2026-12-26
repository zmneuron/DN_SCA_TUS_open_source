#!/bin/bash
set -euo pipefail
D="$(cd -- "$(dirname -- "$0")" && pwd -P)"
cd /root/work/DN_SCA_TUS_full_network_rebuild
export TMPDIR="$D" PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 BLIS_NUM_THREADS=1
export GIT_OPTIONAL_LOCKS=0 GIT_NO_REPLACE_OBJECTS=1
/root/.cache/dn-sca-tus-arm64/bin/python -B "$D/recompute.py"
