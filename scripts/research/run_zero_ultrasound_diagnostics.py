"""A bounded diagnostic set, not a physiological calibration or validation pass."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import yaml

from dn_sca_tus.assets import sha256_file
from dn_sca_tus.paths import package_root
from dn_sca_tus.benchmark.physiology import (
    PhysiologyAssets, intrinsic_response, rebound_response, synapse_response, pc_timing_response, save_response,
)
from dn_sca_tus.benchmark.protocols import DN_TYPES


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    root=package_root();assets=PhysiologyAssets.normal_v2()
    source_hashes={str(p.relative_to(root)):sha256_file(p) for p in (
        root/'src/dn_sca_tus/benchmark/physiology.py',root/'src/dn_sca_tus/benchmark/metrics.py',
        root/'src/dn_sca_tus/benchmark/protocols.py')}
    cases=[]
    for cell in (*DN_TYPES,'purkinje_cell','io'):
        for current in (-50.,0.,50.):
            cases.append((f'intrinsic/{cell}/{current}',lambda cell=cell,current=current:intrinsic_response(cell,current_delta_pA=current)))
    rebound=yaml.safe_load((root/'models/mainline/normal_v2_benchmarks.yaml').read_text())['protocols']['rebound']
    for cell in (*DN_TYPES,'io'):
        cases.append((f'rebound/{cell}',lambda cell=cell:rebound_response(cell,rebound)))
    for cell in DN_TYPES:
        for interval in (10.,50.,100.):
            cases.append((f'synapse/{cell}/{interval}',lambda cell=cell,interval=interval:synapse_response(f'purkinje_to_{cell}',cell,event_times_ms=(100.,100.+interval),duration_ms=400.)))
    for synchrony in (0.,.5):
        for off in (False,True):
            cases.append((f'pc_timing/s{synchrony}_off{off}',lambda synchrony=synchrony,off=off:pc_timing_response(synchrony=synchrony,connection_off=off)))
    rows=[]; reused=0
    for index,(name,run) in enumerate(cases):
        destination=out/name
        previous=destination/'diagnostic_provenance.json'
        if previous.is_file():
            meta=json.loads(previous.read_text()); summary=json.loads((destination/'response.json').read_text())
            if meta.get('code_hashes')!=source_hashes or meta.get('assets')!=assets.provenance() or sha256_file(Path(summary['raw_response']))!=summary['raw_sha256']:
                raise RuntimeError(f'Existing diagnostic differs; preserve it and use a new output version: {name}')
            reused+=1
        else:
            summary=save_response(run(),destination)
            previous.write_text(json.dumps({'code_hashes':source_hashes,'assets':assets.provenance()},indent=2)+'\n')
        rows.append({'case':name,**summary['metrics'],'raw_response':summary['raw_response']})
        print(f'{index+1}/{len(cases)} {name}',flush=True)
    with (out/'diagnostic_metrics.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader();writer.writerows(rows)
    status={'status':'diagnostics_completed_not_biologically_validated','case_count':len(cases),'reused_case_count':reused,
            'normal_parameters_modified':False,'ultrasound_enabled':False,'G2_passed':False,
            'missing':['condition-matched held-out physiological targets','independent local inhibitory identity',
                       'full-network timing specificity','final-candidate numerical convergence'],
            'code_hashes':source_hashes,'assets':assets.provenance()}
    (out/'diagnostic_status.json').write_text(json.dumps(status,indent=2)+'\n');print(json.dumps(status,indent=2))


if __name__=='__main__':main()
