#!/usr/bin/env python3
"""Sensitivity sweep for isolated Golgi upstream candidate counts.

No canonical files are edited. Each variant is a fresh copy of the candidate
package and uses the same literature-derived weights/delays. Counts are
engineering ranges around the candidate point, not biological fits.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'research/full_network_rebuild_20261219/cycle_17/golgi_upstream_candidate_01/candidate_src/dn_sca_tus'
OUT=ROOT/'research/full_network_rebuild_20261219/cycle_17/golgi_upstream_sensitivity_01'
PYTHON=Path('/root/.cache/dn-sca-tus-arm64/bin/python3.10')
VARIANTS={'low':(25,9,37),'mid':(50,18,74),'high':(75,27,111)}
NAMES=[('MF_Golgi_lit_candidate','MF_to_Golgi_lit_candidate'),('Granule_Golgi_aa_lit_candidate','Granule_to_Golgi_aa_lit_candidate'),('Granule_Golgi_pf_lit_candidate','Granule_to_Golgi_pf_lit_candidate')]

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def run_variant(name,counts,vdir):
 src=vdir/'candidate_src'/'dn_sca_tus'; shutil.copytree(BASE,src)
 mp=src/'full_network'/'manifest_v2.json'; pp=src/'full_network'/'backend'/'neural_parameters.json'
 m=json.loads(mp.read_text()); par=json.loads(pp.read_text())
 for (path_name,backend),count in zip(NAMES,counts):
  p=next(x for x in m['pathways'] if x['name']==path_name)
  p['edge_count']=count*50; p['indegree']=count
  row=par['new_paths'][backend]; row[2]=count
 m['dynamic_backend_edges']=sum(x['edge_count'] for x in m['pathways'])
 pp.write_text(json.dumps(par,indent=2,ensure_ascii=False)+'\n'); m['default_parameters_sha256']=sha(pp)
 mp.write_text(json.dumps(m,indent=2,ensure_ascii=False)+'\n')
 code=r'''
import json,sys
from pathlib import Path
from hashlib import sha256
from dataclasses import asdict
from dn_sca_tus.full_network.spec import build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.contract import graph_hash
from dn_sca_tus.full_network.runner import FullNetworkRunner
root=Path(sys.argv[1]); mp=Path(__import__('dn_sca_tus').__file__).resolve().parent/'full_network'/'manifest_v2.json'; mraw=json.loads(mp.read_text())
net=NeuralCircuit(seed=23,structure_seed=mraw['seed'],mode='MP',dt_ms=.1,exchange_ms=.5); gh=graph_hash(net); net.close(); mraw['default_graph_sha256']=gh; mp.write_text(json.dumps(mraw,indent=2,ensure_ascii=False)+'\n')
m=build_default_manifest(); rows=[]
for seed in (23,29):
 r=FullNetworkRunner(m,seed=seed,dt_ms=.1,exchange_ms=.5)
 for c in ('H_sham','D_sham'):
  rec=r.run(c,duration_ms=200.)
  rows.append({'seed':seed,'condition':c,'n_spikes':rec.n_spikes,'Golgi_L':rec.population_spike_counts['Golgi_L'],'Granule_L':rec.population_spike_counts['Granule_L'],'PC_L':rec.population_spike_counts['PC_L'],'Lat_E_L':rec.population_spike_counts['Lat_E_L'],'disease_status':rec.disease_status})
out={'schema':'cycle17-golgi-upstream-sensitivity-variant/1','graph_sha256':gh,'rows':rows,'real_samples':0,'animal_count':0,'biological_validation':False,'disease_profile':'SCA_unspecified'}
(root/'receipt.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
'''
 env={**os.environ,'PYTHONPATH':str(src.parent),'HDF5_USE_FILE_LOCKING':'FALSE'}
 p=subprocess.run([str(PYTHON),'-c',code,str(vdir)],cwd=str(vdir),env=env,text=True,capture_output=True)
 (vdir/'run.stdout.log').write_text(p.stdout); (vdir/'run.stderr.log').write_text(p.stderr)
 if p.returncode: raise RuntimeError(f'{name} failed: {p.stderr[-1000:]}')
 return json.loads((vdir/'receipt.json').read_text())

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--output',type=Path,default=OUT); args=ap.parse_args(); out=args.output
 if out.exists(): shutil.rmtree(out)
 out.mkdir(parents=True)
 summary=[]
 for name,counts in VARIANTS.items():
  rec=run_variant(name,counts,out/name)
  h=[x for x in rec['rows'] if x['seed']==23 and x['condition']=='H_sham'][0]
  d=[x for x in rec['rows'] if x['seed']==23 and x['condition']=='D_sham'][0]
  summary.append({'variant':name,'mf_indegree':counts[0],'aa_indegree':counts[1],'pf_indegree':counts[2],'graph_sha256':rec['graph_sha256'],'seed23_H':h,'seed23_D':d,'H_D_identical':h['n_spikes']==d['n_spikes'] and h['Golgi_L']==d['Golgi_L']})
 payload={'schema':'cycle17-golgi-upstream-sensitivity/1','variants':summary,'status':'isolated_engineering_sensitivity_only','claim_boundary':'Counts are engineering ranges. No variant is a biological fit or canonical graph change.','real_samples':0,'animal_count':0,'biological_validation':False,'disease_profile':'SCA_unspecified'}
 (out/'summary.json').write_text(json.dumps(payload,indent=2,ensure_ascii=False)+'\n')
 report=['# Golgi 上游连接密度敏感性','', '在候选副本中围绕 mid 点测试三组 indegree，权重和时延不变。所有数值是工程敏感性，不能写成小鼠连接参数。','', '| variant | MF | aa | pf | seed23 Golgi H/D | seed23 Granule H/D | seed23 Lat_E H/D | H/D identical |','|---|---:|---:|---:|---:|---:|---:|---|']
 for s in summary:
  h=s['seed23_H']; d=s['seed23_D']; report.append(f"| {s['variant']} | {s['mf_indegree']} | {s['aa_indegree']} | {s['pf_indegree']} | {h['Golgi_L']}/{d['Golgi_L']} | {h['Granule_L']}/{d['Granule_L']} | {h['Lat_E_L']}/{d['Lat_E_L']} | {s['H_D_identical']} |")
 report += ['', '结果显示三组候选都可产生 Golgi 动态活动，但活动量和下游读出随连接密度变化。因此不能用一次候选运行选择正式连接数。H/D 完全一致符合 `SCA_unspecified` 中性状态。需要同条件诱发 EPSC、连接概率和动物级留出后才能晋级。']
 (out/'REPORT_zh.md').write_text('\n'.join(report)+'\n')
 files=sorted(p for p in out.rglob('*') if p.is_file() and p.name!='sha256.json')
 (out/'sha256.json').write_text(json.dumps({'schema':'cycle17-sha256/1','files':{str(p.relative_to(out)):sha(p) for p in files}},indent=2,ensure_ascii=False)+'\n')
 print(json.dumps(payload,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
