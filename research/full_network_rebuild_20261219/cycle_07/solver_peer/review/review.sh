#!/usr/bin/env bash
# Usage: bash review.sh [REPO] [EXISTING_CACHE]
# If provided, EXISTING_CACHE is only read. Otherwise fresh synthetic cases are simulated.
set -euo pipefail
base=$(cd "$(dirname "$0")" && pwd -P)
repo=${1:-/root/work/DN_SCA_TUS_full_network_rebuild}
rev=db8fef56206967fb6f21d28b80a44100e3791c32
py=/root/.cache/dn-sca-tus-arm64/bin/python
export PATH="/root/.cache/dn-sca-tus-arm64/bin:$PATH"
dest=$(mktemp -d /tmp/dn-solver07-check-XXXXXXXX)
echo "$dest"
cd "$dest"
mkdir archive evidence
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export TMPDIR="$dest" XDG_CACHE_HOME="$dest/.cache" PYTHONPATH="$dest/archive/src"
export CASE_SRC="$PYTHONPATH" CASE_EVIDENCE="$dest/evidence"
git -C "$repo" archive "$rev" -- src/dn_sca_tus | tar -xf - -C archive
if [[ -n "${2:-}" ]]; then
    export CASE_CACHE="$2"
else
    mkdir cache
    export CASE_CACHE="$dest/cache"
    "$py" "$base/simulate.py"
    "$py" "$base/counterexamples.py"
fi
"$py" "$base/recompute.py"
"$py" "$base/matched.py"
echo "Evidence in $CASE_EVIDENCE"
