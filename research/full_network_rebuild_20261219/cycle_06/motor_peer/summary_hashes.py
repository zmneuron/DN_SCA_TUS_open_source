"""Compact and stable per-array record of all temporary outputs."""
from pathlib import Path
from hashlib import sha256
import json
import platform
import subprocess
import sys
import numpy as np
import pytest
o=Path('peer')
def dig(path):
    return sha256(path.read_bytes()).hexdigest()
def summarize(path):
    with np.load(path,allow_pickle=False) as f:
        return {k:dict(shape=list(f[k].shape),dtype=f[k].dtype.str,sha256=sha256(f[k].tobytes()).hexdigest())
                for k in sorted(f.files)}
arrays={str(p):summarize(p) for p in [*o.glob('*.npz'),*(o/'paired_replay').glob('*.npz')]}
src=Path('src/dn_sca_tus/full_network')
paths=[*src.rglob('*.py'),*src.rglob('*.json'),*src.rglob('*.npz'),*src.rglob('*.c'),
       Path('src/dn_sca_tus/__init__.py'),Path('src/dn_sca_tus/config.py'),
       Path('tests/unit/test_full_network_cell_contract.py'),Path('tests/unit/test_full_network_motor_clock.py'),
       Path('scripts/research/audit_network_motor_paths.py'),Path('scripts/research/network_artifacts.py'),
       Path('research/full_network_rebuild_20261219/cycle_06/protocol.md'),
       Path('research/full_network_rebuild_20261219/cycle_06/behavior_peer/results.json'),
       Path('research/full_network_rebuild_20261219/cycle_06/motor_paths_01/sha256.json')]
sources={str(p):dig(p) for p in paths}
env=dict(python=sys.version,executable=sys.executable,platform=platform.platform(),numpy=np.__version__,
         pytest=pytest.__version__,compiler=subprocess.check_output(['cc','--version'],text=True).splitlines()[0])
for name,data in [('source_sha256',sources),('array_sha256',arrays),('environment',env)]:
    (o/(name+'.json')).write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
