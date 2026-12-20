#!/usr/bin/env bash
# Read the original Git object, isolate all generated data, and compare with the saved audit.
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
root="$(git -C "$here" rev-parse --show-toplevel)"
revision=dbb4150108a530cdba53fec6e91cdac3d7ac519e
work="$(mktemp -d /tmp/dn_behavior_dbb41501.XXXXXXXX)"
echo "Audit working directory: $work"
git -C "$root" archive "$revision" \
  src/dn_sca_tus/__init__.py src/dn_sca_tus/config.py src/dn_sca_tus/full_network \
  healthy_mouse_closed_loop_precise/model \
  tests/unit/test_full_network_body.py tests/unit/test_full_network_runner.py \
  tests/unit/test_full_network_spec.py \
  docs/FULL_NETWORK_OPTIMIZATION_PLAN.md docs/FINAL_FULL_NETWORK_REBUILD_SPEC.md \
  research/full_network_rebuild_20261219/cohort/protocol_zh.md \
  research/full_network_rebuild_20261219/body_trace_schema.md \
  research/full_network_rebuild_20261219/final_audit.md | tar --extract --directory "$work"
cp "$here/audit.py" "$work/audit.py"
cd "$work"
export HOME="$work" XDG_CACHE_HOME="$work" TMPDIR="$work"
export PYTHONPATH=.:src PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python_bin=/root/.cache/dn-sca-tus-arm64/bin/python
"$python_bin" -m pytest -q -p no:cacheprovider \
  tests/unit/test_full_network_body.py \
  tests/unit/test_full_network_spec.py::test_behavior_summary_preserves_failure_and_missing_completion \
  tests/unit/test_full_network_runner.py | tee selected_tests.txt
"$python_bin" audit.py "$revision"
if [[ -f "$here/source_sha256.json" && -f "$here/results.json" ]]; then
  diff -u "$here/source_sha256.json" source_sha256.json
  diff -u "$here/results.json" results.json
  echo "Pinned source and audit results match. This verifies reproducibility only."
fi
