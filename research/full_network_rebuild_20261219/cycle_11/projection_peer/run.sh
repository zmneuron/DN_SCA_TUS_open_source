#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname -- "$0")"
umask 077
mkdir -p .tmp
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PYTHONPATH="$PWD/base/src" TMPDIR="$PWD/.tmp"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
sha256sum --check --quiet registration.sha256
(cd base && sha256sum --check --quiet ../snapshot.sha256)
exec /root/.cache/dn-sca-tus-arm64/bin/python -B independent.py
