"""Independently recompute preregistered engineering readouts and check actual wiring."""
import argparse
import csv
import gzip
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUN = 'results/s101_MP_pos2_base'
CAPTURE = 'docs/research/requirements_start.json'

def digest(relative):
    h=sha256()
    with (ROOT/relative).open('rb') as f:
        for chunk in iter(lambda:f.read(1 << 20),b''):h.update(chunk)
    return h.hexdigest()
def read(path):
    return json.loads((ROOT/path).read_text())
def csv_rows(path):
    with (ROOT/path).open(newline='') as f:return list(csv.DictReader(f))

def audit():
    run=read(RUN+'/run.json'); cfg=read(RUN+'/config_used.json'); events=read(RUN+'/raw/events.json')
    graph=(ROOT/RUN/run['graph']).resolve().relative_to(ROOT); cells=csv_rows(graph/'cells.csv')
    for ref,val in run['code_sha256'].items():
        assert digest(ref)==val==digest(run['source_archive'][ref]),ref
    assert run['config_sha256']==digest(RUN+'/config_used.json')
    assert all(digest(p)==h for p,h in run['output_sha256'].items())
    assert run['review_context']['requirements_sha256']==digest(CAPTURE)
    assert all(int(cell['gid'])==i for i,cell in enumerate(cells))
    labels=np.array([r['population'] for r in cells])
    pathways=csv_rows(graph/'pathways.csv')
    bypath=defaultdict(list)
    with gzip.open(ROOT/graph/'edges.csv.gz','rt') as f:
        for r in csv.DictReader(f):
            path=pathways[int(r['path_id'])]
            pre,post=cells[int(r['source_gid'])],cells[int(r['target_gid'])]
            assert pre['population']==path['source'] and post['population']==path['target']
            assert float(r['delay_ms'])==float(path['delay_ms'])>0 and path['receptor']==r['receptor']
            if path['name']=='Lat_to_VL':assert pre['candidate_Lat_to_VL']=='1' and post['population']=='VL_R'
            bypath[path['name']].append((int(pre['local_id']),int(post['local_id'])))
    with np.load(ROOT/'model/scaffold_edges.npz',allow_pickle=False) as addr:
        for name,record in cfg['neural']['scaffold_paths'].items():
            assert sorted(bypath[name])==sorted(map(tuple,addr[record[2]].tolist())),name
    assert all(len(bypath[r['name']])==int(r['n_edges']) for r in pathways)
    fast=set(bypath['mossy_fibers_to_dn_excitatory_glutamatergic'])
    slow=set(bypath['mossy_fibers_to_dn_excitatory_glutamatergic_slow'])
    assert (len(fast),len(slow),len(fast&slow))==(1125,1125,51)
    physical_paths=dict(cell_count=len(cells),populations=len(set(labels)),edge_count=sum(map(len,bypath.values())),
                        pathway_count=len(pathways),imported_chemical_path_count=len(cfg['neural']['scaffold_paths']),
                        verified_fast_slow_common_pairs=len(fast&slow),pc_lat_pairs=len(bypath['purkinje_to_dn_excitatory_glutamatergic']))
    with np.load(ROOT/RUN/'raw/signals.npz',allow_pickle=False) as sample:
        gids=sample['spike_gid'];t=sample['spike_time_ms'];tobs=sample['t_ms']
        assert gids.min()>=0 and gids.max()<len(cells)
        assert np.all((t[1:]>t[:-1]) | ((t[1:]==t[:-1]) & (gids[1:]>gids[:-1])))
        assert np.all(np.isfinite(sample['emg'])) and np.all(np.isfinite(sample['q_rad']))
        assert not (sample['load_N']<0).any()
        popcounts=np.bincount(gids,minlength=len(cells))
        values=dict(duration_s=(tobs[-1]-tobs[0])/1000.,max_load_N=float(sample['load_N'].max()),
                    perturbation_count=float(events['td0'] is not None))
        for quantity,pop in [('lat_spikes','Lat_E_L'),('vl_spikes','VL_R'),('motor_spikes','MN')]:
            values[quantity]=int(popcounts[labels==pop].sum())
        assert np.any(sample['applied_counts']>0)
    raw_csv={r['quantity']:r for r in csv_rows(RUN+'/raw/module_metrics.csv')}
    assert values.keys()==raw_csv.keys()
    capture=read(CAPTURE); measured=[]
    for req in capture['scope']['requirements'].values():
        rule=req['acceptance']['module_metrics'][0]
        name=rule['name']; value=float(values[name])
        # "assignments" is the natural-language count unit for an assigned trial.
        observed_unit=raw_csv[name]['unit']; standard_unit='count' if observed_unit=='assignments' else observed_unit
        assert standard_unit==rule['unit'] and float(raw_csv[name]['value'])==value,name
        if 'expected' in rule:assert value==rule['expected'],(name,value)
        else:assert rule['bounds'][0]<=value<=rule['bounds'][1],(name,value)
        measured.append({k:v for k,v in rule.items() if k not in ('module_id',)}|{'actual':value})
    td0=events['td0'];target=events['target_rung'];td1=events['td1']
    assert target==td0['rung']+cfg['protocol']['target_stride_rungs']
    assert td0['confirm_ms']>=td0['touch_ms']+cfg['protocol']['minimum_load_dwell_ms']
    assert td1 is not None and td1['touch_ms']>td0['confirm_ms']
    assert any(td0['confirm_ms']<lo<=td1['touch_ms'] for lo in events['release_ms'])
    assert len([row for row in events['contacts'] if row['confirm_ms']<td0['touch_ms']])>=cfg['protocol']['history_contacts']
    pitch=cfg['protocol']['rung_pitch_mm']
    e=td1['x_mm']-td1['wheel_mm']-target*pitch
    e_within=td1['x_mm']-td1['wheel_mm']-td1['rung']*pitch
    assert abs(e-e_within-(td1['rung']-target)*pitch)<1e-9
    modules=read('model/module_contracts.json')['modules']
    data=sorted({str(graph/'cells.csv'),str(graph/'edges.csv.gz'),str(graph/'pathways.csv'),*run['output_sha256']})
    runtime_ref='docs/research/runtime_instances.json'
    getter='tools/check_construction.py'
    read_values=[]
    for kind in ('PC_L','VL_R','Lat_E_L','MN'):
        subset=[r for r in cells if r['population']==kind]
        for k,column,j,unit in [('C_pF','C_pF',1,'pF'),('EL_mV','EL_mV',3,'mV')]:
            read_values.append(dict(parameter_id=kind+'.'+k,config_path=f'/neural/populations/{kind}/{j}',
                object_ids=[r['gid'] for r in subset],values=[float(r[column]) for r in subset],unit=unit,
                count_path=f'/neural/populations/{kind}/0',getter_ref=getter))
    read_values.append(dict(parameter_id='duration_s',config_path='/protocol/duration_s',object_ids=[run['run_id']],
                            values=[values['duration_s']],unit='s',getter_ref=getter))
    export=dict(schema_version=1,run_id=run['run_id'],config_sha256=run['config_sha256'],
                code_sha256={getter:digest(getter)},check_ref='docs/research/engineering_check.json',parameters=read_values)
    (ROOT/runtime_ref).write_text(json.dumps(export,ensure_ascii=False,separators=(',',':'))+'\n')
    data.append(runtime_ref)
    return dict(schema_version=1,check_id='healthy_rung_primary_semantics',status='passed',command='python tools/check_construction.py --out docs/research/engineering_check.json',
                model_version=run['model_version'],run_id=run['run_id'],run_ref=RUN+'/run.json',module_ids=[m['module_id'] for m in modules],
                step_ids=['build','simulate','analyze'],config_ref=run['config_ref'],config_sha256=run['config_sha256'],
                code_sha256={k:digest(k) for k in sorted({getter}|{p for m in modules for p in m['code_refs']})},
                data_sha256={k:digest(k) for k in data},metrics=measured,
                realized_graph=physical_paths,
                outcome=dict(td0_ms=td0['touch_ms'],td1_ms=td1['touch_ms'],assigned_rung=target,achieved_rung=td1['rung'],
                             signed_error_mm=e,within_hit_mm=e_within,rung_offset_mm=(td1['rung']-target)*pitch),
                claim_scope='单一工程基准的原始文件一致性和真实输出复核，未评价生理符合度。')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    a.out.write_text(json.dumps(audit(),ensure_ascii=False,indent=2)+'\n')
