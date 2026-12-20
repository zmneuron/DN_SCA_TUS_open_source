#!/usr/bin/env bash
# Runs from an archived cycle_06/motor_peer directory, or accepts a local repository as $1.
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
root="${1:-$(git -C "$here" rev-parse --show-toplevel)}"
rev=84d0040a7309f6a06edb195b2ee50d633d19ce44
previous=b224fc3200ef4a5e33e71f88438d4023a1dd96b3
work="$(mktemp -d /tmp/motor_replay_84d0040a.XXXXXXXX)"
echo "Temporary audit directory: $work"
mkdir -p "$work/peer/parent_snapshot"
git -C "$root" archive "$rev" src/dn_sca_tus \
  tests/unit/test_full_network_cell_contract.py tests/unit/test_full_network_motor_clock.py \
  scripts/research/{audit_network_motor_paths,network_artifacts}.py \
  research/full_network_rebuild_20261219/cycle_06/{protocol.md,behavior_peer/results.json,motor_paths_01} \
  | tar -x -C "$work"
git -C "$root" archive "$previous" src/dn_sca_tus/full_network \
  scripts/research/{audit_network_motor_paths,network_artifacts}.py \
  research/full_network_rebuild_20261219/cycle_06/{protocol.md,behavior_peer/results.json} \
  | tar -x -C "$work/peer/parent_snapshot"
git -C "$root" rev-parse "$rev" > "$work/source_commit.txt"
cp "$here"/*.py "$here"/{read_only_bridge.c,protocol.md,registered_at_utc.txt,pre.sha256} "$work/peer/"
cd "$work"
export PYTHONPATH=.:src PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" HOME="$PWD" XDG_CACHE_HOME="$PWD"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
py=/root/.cache/dn-sca-tus-arm64/bin/python
sha256sum --check peer/pre.sha256
cc -fPIC -O3 -std=c99 -shared peer/read_only_bridge.c -lm -o peer/read_only_bridge.so
"$py" -m pytest -q -p no:cacheprovider tests/unit/test_full_network_motor_clock.py \
  tests/unit/test_full_network_cell_contract.py | tee peer/existing_tests.txt
for test in native_probe clock_faults clocks paired_replay check_paths summary_hashes; do
  echo "Running $test"
  "$py" "peer/$test.py" > "peer/$test.log" 2>&1 || { cat "peer/$test.log"; exit 1; }
done
for result in native_probe clock_faults clocks path_validation replay_check source_sha256 array_sha256; do
  diff -u "$here/$result.json" "peer/$result.json"
done
echo "Reproduction matches the archived evidence, including negative results."
