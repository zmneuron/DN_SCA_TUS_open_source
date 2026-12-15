#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for n in 01 02 03; do tail -1 "protocol_${n}.lock" | sha256sum --check -; done
python3 -B extract.py
python3 -B compare.py
python3 -B signs.py
/root/.cache/dn-sca-tus-arm64/bin/python -B article.py
python3 -B crosscheck.py
