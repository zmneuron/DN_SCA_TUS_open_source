#!/usr/bin/env bash
# Re-export only pinned files in an isolated temporary folder. No fetch, native simulation or sample access.
set -euo pipefail
umask 077
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 GIT_NO_LAZY_FETCH=1 GIT_TERMINAL_PROMPT=0
base=$(cd "$(dirname "$0")" && pwd)
repo=${1:-/root/work/DN_SCA_TUS_full_network_rebuild}
py=${PYTHON:-/root/.cache/dn-sca-tus-arm64/bin/python}
h=fcce7b60126afacc222ab4ada2996cc37936469f
(cd "$base" && sha256sum --quiet -c SHA256SUMS && sha256sum --quiet -c criteria.sha256)
temp=$(mktemp -d "${TMPDIR:-/tmp}/neural_readout_14_replay.XXXXXXXX")
printf 'Replay directory %s\n' "$temp"
mkdir "$temp/export" "$temp/out"
git -C "$repo" show -s --format='%H %T %aI %s' "$h" > "$temp/commit.txt"
cmp "$base/commit.txt" "$temp/commit.txt"
mapfile -t files < "$base/paths.txt"
git -C "$repo" archive "$h" -- "${files[@]}" | tar -xf - -C "$temp/export"
cd "$temp/export"
sha256sum --quiet -c "$base/source.sha256"
export PYTHONPATH="$temp/export/src"
for entry in audit gate; do
    prefix=""
    if [[ "$entry" == "gate" ]]; then prefix="gate."; fi
    status=0
    "$py" "$base/$entry.py" "$temp/out" >"$temp/out/${prefix}stdout.log" 2>"$temp/${prefix}stderr.log" || status=$?
    printf '%s\n' "$status" > "$temp/out/$entry.exit"
    sed "s|$temp/export/|<snapshot>/|g" "$temp/${prefix}stderr.log" > "$temp/out/${prefix}stderr.log"
    cat "$temp/out/${prefix}stdout.log" "$temp/out/${prefix}stderr.log"
    cmp "$base/$entry.exit" "$temp/out/$entry.exit"
done
for item in cases.csv results.json gate.json stdout.log stderr.log gate.stdout.log gate.stderr.log; do
    cmp "$base/$item" "$temp/out/$item"
done
# Keep only the small audit outputs from this replay.
"$py" - "$temp/export" <<'PY'
from pathlib import Path
import shutil, sys
directory=Path(sys.argv[1]).resolve()
assert directory.name=="export" and directory.parent.name.startswith("neural_readout_14_replay.")
shutil.rmtree(directory)
PY
printf 'Reproduced hashes, expected exit codes, and byte-identical results. The baseline gate intentionally exits 1.\n'
