#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
sha256sum --quiet --check SHA256SUMS
sha256sum --quiet --check REGISTER.sha256
sha256sum --quiet --check ADDITIONAL.sha256
repo=$(cat repository)
rev=$(cat commit)
py=/root/.cache/dn-sca-tus-arm64/bin/python
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
out=$(mktemp -d /tmp/dn_port_audit.XXXXXXXX)
printf 'Read-only source archive and results in %s\n' "$out"
mapfile -t files < source.paths
test "$(git -C "$repo" rev-parse --verify "$rev^{commit}")" = "$rev"
git -C "$repo" ls-tree -r "$rev" -- "${files[@]}" | cmp - GIT_BLOBS
git -C "$repo" archive "$rev" -- "${files[@]}" | tar -xf - -C "$out"
cd "$out"
sha256sum --quiet --check "$here/SOURCE.sha256"
"$py" -I -B "$here/numerics.py" "$out" > numerics.jsonl
"$py" -I -B "$here/interfaces.py" > interfaces.jsonl
"$py" -I -B "$here/archive.py" > archive.jsonl
for result in numerics interfaces archive; do
    cmp "$result.jsonl" "$here/evidence/$result.jsonl"
done
printf '%s\n' 'Reproduced all three evidence files, including preserved counterexamples.'
