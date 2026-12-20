#!/usr/bin/env bash
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
origin="$(git -C "$here" rev-parse --show-toplevel)"
sandbox="$(mktemp -d /tmp/dn-cohort-peer.XXXXXXXX)"
echo "Validation directory $sandbox"
cp -r "$here/." "$sandbox"
mkdir "$sandbox/baseline"
git -C "$origin" archive "$(cat "$here/commit")" src/dn_sca_tus/full_network src/dn_sca_tus/__init__.py src/dn_sca_tus/config.py src/dn_sca_tus/final_model tests/unit scripts/research pyproject.toml | tar -xf - -C "$sandbox/baseline"
cd "$sandbox/baseline"
sha256sum --check --quiet ../review.sha256
sha256sum --check --quiet ../prereg.sha256
sha256sum --check --quiet ../supplement.sha256
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src TMPDIR="$sandbox"
for script in round2 legacy supplement; do
  python "../$script.py" > "../recheck_$script.log" 2>&1
done
python - <<'PY'
import json
from pathlib import Path
for name,old in zip(["round2","legacy","supplement"],["probes-_gs4gkjz","probes-0057htfo","probes-5sjjigaq"]):
    first=Path("../recheck_"+name+".log").read_text().splitlines()[0]
    a=json.loads((Path("..")/old/"results.json").read_text())["tests"]
    b=json.loads((Path(first)/"results.json").read_text())["tests"]
    diff=[k for k in set(a)|set(b) if a.get(k)!=b.get(k)]
    print(name,len(a),len(b),diff)
    assert not diff
PY
