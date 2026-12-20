#!/bin/bash
set -euo pipefail
umask 077
review=$(cd -- "$(dirname -- "$0")" && pwd)
commit=413a4bd9305b65b9de8b7d7e2ac898cd8695f683
out=$(mktemp -d /tmp/dn_beam09_XXXXXXXX)
chmod 700 "$out"
printf 'Reproduction directory %s\n' "$out"
git -C /root/work/DN_SCA_TUS_full_network_rebuild archive "$commit" \
    src/dn_sca_tus scripts/research/{audit_network_beam,audit_network_conditional,network_artifacts}.py \
    tests/unit/test_full_network_{beam,trajectory}.py \
    research/full_network_rebuild_20261219/cycle_09/{protocol.md,beam_01} \
    research/full_network_rebuild_20261219/cycle_06/behavior_protocol.md | tar -x -C "$out"
cd "$out"
sha256sum --check "$review/SOURCE_SHA256"
mkdir review
cp "$review/recheck.py" review/
PYTHONPATH=.:src PYTHONDONTWRITEBYTECODE=1 /root/.cache/dn-sca-tus-arm64/bin/python review/recheck.py >review/commands.log 2>&1
for f in results.json failures.json commands.log; do cmp "$review/$f" "review/$f"; done
cat review/commands.log
