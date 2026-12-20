#!/usr/bin/env bash
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
origin="$(git -C "$here" rev-parse --show-toplevel)"
sandbox="$(mktemp -d /tmp/dn-drive-peer.XXXXXXXX)"
echo "Validation directory $sandbox"
cp -r "$here/." "$sandbox"
mkdir "$sandbox/work"
cd "$sandbox"
git -C "$origin" archive "$(cat commit.txt)" src/dn_sca_tus/full_network src/dn_sca_tus/__init__.py src/dn_sca_tus/config.py research/full_network_rebuild_20261219/cycle_04/routes_01 research/full_network_rebuild_20261219/cycle_04/protocol.md scripts/research | tar -xf - -C work
sha256sum --check --quiet all.sha256
echo "Verified $(wc -l <all.sha256) entries"
mkdir temp
export TMPDIR="$PWD/temp" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src
cd work
python ../crosscheck.py rerun_new
python ../double_match.py double_new
cd ..
diff -qr run_01 rerun_new
diff -qr double_01 double_new
echo "Both comparisons byte-identical"
