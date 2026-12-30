#!/usr/bin/env python3
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, textwrap
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
DEFAULT=ROOT/'research/full_network_rebuild_20261219/cycle_17/golgi_upstream_candidate_01'
PYTHON=Path('/root/.cache/dn-sca-tus-arm64/bin/python3.10')

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--candidate',type=Path,default=DEFAULT); args=ap.parse_args(); out=args.candidate.resolve(); src=out/'candidate_src'
 code=r'''
import json,sys
from pathlib import Path
from hashlib import sha256
from dataclasses import asdict
from dn_sca_tus.full_network.spec import build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.contract import graph_hash
from dn_sca_tus.full_network.runner import FullNetworkRunner
root=Path(sys.argv[1]); mpath=src=Path(__import__('dn_sca_tus').__file__).resolve().parent/'full_network'/'manifest_v2.json'
m=build_default_manifest(); net=NeuralCircuit(seed=29,structure_seed=m.seed,mode='MP',dt_ms=.1,exchange_ms=.5); gh=graph_hash(net); net.close()
r=FullNetworkRunner(m,seed=29,mode='MP',dt_ms=.1,exchange_ms=.5,strict=True)
rows=[]
for c in ('H_sham','D_sham'):
 rec=r.run(c,duration_ms=200.)
 rows.append({'condition':c,'n_spikes':rec.n_spikes,'Golgi_L':rec.population_spike_counts['Golgi_L'],'Granule_L':rec.population_spike_counts['Granule_L'],'Lat_E_L':rec.population_spike_counts['Lat_E_L'],'disease_status':rec.disease_status})
receipt=json.loads((root/'receipt.json').read_text()); expected=receipt['candidate_graph_sha256']
out={'schema':'cycle17-golgi-upstream-candidate-verification/1','seed':29,'graph_sha256':gh,'graph_matches_primary':gh==expected,'rows':rows,'same_H_D_counts':rows[0]['n_spikes']==rows[1]['n_spikes'] and rows[0]['Golgi_L']==rows[1]['Golgi_L'],'golgi_active':all(x['Golgi_L']>0 for x in rows),'real_samples':0,'animal_count':0,'biological_validation':False}
(root/'verification_seed29.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
if not out['graph_matches_primary'] or not out['same_H_D_counts'] or not out['golgi_active']: raise SystemExit(1)
'''
 p=subprocess.run([str(PYTHON),'-c',code,str(out)],cwd=str(out),env={**os.environ,'PYTHONPATH':str(src),'HDF5_USE_FILE_LOCKING':'FALSE'},text=True,capture_output=True)
 (out/'verification.stdout.log').write_text(p.stdout); (out/'verification.stderr.log').write_text(p.stderr)
 if p.returncode: raise SystemExit(p.returncode)
 print((out/'verification_seed29.json').read_text())
if __name__=='__main__': main()
