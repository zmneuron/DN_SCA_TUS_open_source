#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
repo="${1:-/root/work/DN_SCA_TUS_full_network_rebuild}"
py="${PYTHON_BIN:-/root/.cache/dn-sca-tus-arm64/bin/python}"
commit="$(cat "$here/source_commit.txt")"
test "$(git -C "$repo" rev-parse "$commit^{commit}")" = "$commit"
work="$(mktemp -d /tmp/synaptic-review-rerun.XXXXXXXX)"
echo "Reproduction directory $work"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export BLIS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH="$work/src" TMPDIR="$work"
cases=(tests/unit/test_full_network_{synaptic,replay,origin}.py)
git -C "$repo" archive "$commit" src/dn_sca_tus/full_network "${cases[@]}" | tar -x -C "$work"
cd "$work"
# Isolated package marker prevents fallback to a pre-installed parent package.
touch src/dn_sca_tus/__init__.py
cp "$here/reproduce.py" .
"$py" -m pytest -q -p no:cacheprovider --basetemp "$work/pytest_temp" "${cases[@]}" | tee pytest.log
for check in conditional exchange arithmetic prior; do
    "$py" reproduce.py "$check" > "$check.json"
    "$py" - "$here/$check.json" "$check.json" <<'PY'
import json,sys
with open(sys.argv[1]) as f: expected=json.load(f)
with open(sys.argv[2]) as f: actual=json.load(f)
if actual!=expected: raise SystemExit(f"Changed result in {sys.argv[2]}")
print("Reproduced",sys.argv[2])
PY
done
