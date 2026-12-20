#!/usr/bin/env bash
set -euo pipefail
project=/root/work/DN_SCA_TUS_full_network_rebuild
commit=c409646063c6474f929c299dae1c0c581d95b82a
before="$(cd -- "$(dirname -- "$0")" && pwd)"
export OUT
OUT=$(mktemp -d /tmp/dn_port08_repeat_XXXXXXXX)
mkdir "$OUT"/{tree,results,scripts,tmp}
export TMPDIR="$OUT/tmp" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export PY=/root/.cache/dn-sca-tus-arm64/bin/python
export MOD=src/dn_sca_tus/full_network SRC=research/full_network_rebuild_20261219/cycle_08/sources_01
printf 'Reconstruction directory %s\n' "$OUT"
git -C "$project" rev-parse "${commit}^{commit}" > "$OUT/commit"
git -C "$project" archive "$commit" "$MOD" src/dn_sca_tus/__init__.py src/dn_sca_tus/config.py "$SRC" | tar -x -C "$OUT/tree"
cp "$before"/*.py "$OUT/scripts/"
cd "$OUT/tree"
for check in offline probes clock_probes summary; do
  "$PY" "$OUT/scripts/$check.py" > "$OUT/results/$check.stdout" 2> "$OUT/results/$check.stderr"
done
printf 'See %s/results/summary.json\n' "$OUT"
