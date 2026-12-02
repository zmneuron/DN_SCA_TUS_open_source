"""Extract the matched development runs from v1 on its unchanged 2-ms observation grid."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('legacy_results',type=Path)
a=p.parse_args()
saved={}; refs={}
for seed in (101,102,103):
    rid=f's{seed}_MP_zero_base'
    f=a.legacy_results/rid/'raw/signals.npz'
    with np.load(f) as z:
        ix=(z['t_ms']>=11000)&(z['t_ms']<15000)
        for key in ('contact','rung_id','t_ms'):
            saved[f'{seed}_{key}']=z[key][ix]
    refs[rid]=hashlib.sha256(f.read_bytes()).hexdigest()
out=root/'data/v1_support_observations.npz'
np.savez_compressed(out,**saved)
(root/'data/v1_support_provenance.json').write_text(json.dumps(dict(raw_sha256=refs,archive_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),interval_ms=[11000,15000],right_exclusive=True,channel_grid_ms=2),indent=2)+'\n')
