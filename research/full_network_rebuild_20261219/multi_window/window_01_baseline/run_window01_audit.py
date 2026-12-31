#!/usr/bin/env python3
"""隔离的窗口一审查脚本。

只读主工作树的 canonical manifest/source。所有结果写入本脚本所在目录。
本脚本不修改共同 manifest、runner、疾病模块或 TUS 核心模块。
"""
from __future__ import annotations
import json, math, os, platform, subprocess, sys, time
from collections import defaultdict
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[5]  # /root/work/DN_SCA_TUS_open_source
OUT = Path(__file__).resolve().parent
PARENT = Path('/root/work/DN_SCA_TUS_full_network_rebuild')
SRC = PARENT/'src'
MANIFEST_PATH = SRC/'dn_sca_tus/full_network/manifest_v2.json'
PARAM_PATH = SRC/'dn_sca_tus/full_network/backend/neural_parameters.json'
sys.path.insert(0, str(SRC))

from dn_sca_tus.full_network import build_default_manifest, FullNetworkRunner
from dn_sca_tus.full_network.backend.neural import NeuralCircuit, POPULATIONS, PORTS
from dn_sca_tus.full_network.endpoints import cell_endpoints
from dn_sca_tus.final_model.model_hierarchy import (
    ConductanceInput, SimulationConfig, compare_model_hierarchy,
)

TARGET_POPS = ('MF_L','Granule_L','Golgi_L','Basket_L','Stellate_L','PC_L',
               'Lat_E_L','Lat_I_local_L','Lat_I_NO_L','IO_L')

def file_sha(path: Path) -> str:
    h=sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''): h.update(b)
    return h.hexdigest()

def finite_or_none(x):
    return None if x is None or not np.isfinite(float(x)) else float(x)

def json_safe(x):
    """Convert numpy scalars and undefined engineering metrics to JSON null."""
    if isinstance(x, dict): return {str(k): json_safe(v) for k,v in x.items()}
    if isinstance(x, (list, tuple)): return [json_safe(v) for v in x]
    if isinstance(x, np.ndarray): return json_safe(x.tolist())
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(float(x)) else float(x)
    if isinstance(x, (np.integer,)): return int(x)
    return x

def metrics_by_population(raw, duration_ms):
    out={}
    for pop, gids in raw['population_gids'].items():
        gids=np.asarray(gids,dtype=int)
        c=cell_endpoints(raw)
        row={}
        for key in ('spike_count','firing_rate_hz','isi_cv','cv2','long_pause_fraction','long_pause_time_fraction'):
            a=np.asarray(c[key])[gids]
            vals=a[np.isfinite(a)]
            row[key+'_mean']=finite_or_none(np.mean(vals)) if len(vals) else None
            row[key+'_n']=int(len(vals))
        row['n_cells']=int(len(gids)); row['n_active']=int(np.sum(c['active_fraction'][gids] > 0))
        row['n_silent']=int(len(gids)-row['n_active'])
        out[pop]=row
    return out

def architecture_probe(manifest):
    # Native graph inspection is read-only and uses the same fixed structure seed.
    backend=NeuralCircuit(seed=23, structure_seed=manifest.seed, mode='MP', dt_ms=0.1, exchange_ms=0.5)
    try:
        pop_gid={p:backend.population_gids(p) for p in POPULATIONS}
        gid_to_pop=np.empty(len(backend.cells), dtype=object)
        for p,gids in pop_gid.items(): gid_to_pop[gids]=p
        indeg=defaultdict(int); outdeg=defaultdict(int); edge_counts=defaultdict(int)
        pathway_rows=[]
        for idx,p in enumerate(backend.pathways):
            e=backend.edges[backend.edges[:,2]==idx]
            src,tgt=p['source'],p['target']
            edge_counts[p['name']]=int(len(e))
            outdeg[src]+=len(e); indeg[tgt]+=len(e)
            pathway_rows.append({
                'name':p['name'],'source':src,'target':tgt,'port':p['receptor'],
                'edge_count_native':int(len(e)),'delay_ms':float(p['delay_ms']),
                'peak_nS':float(p['peak_nS']),'sign':('inhibitory' if p['receptor']=='IN' else 'excitatory' if p['peak_nS']>0 else 'inactive'),
                'source_type':p['source_type'],'nominal_event_edges_per_source_spike':int(len(e)),
            })
        pop_rows=[]
        for p in TARGET_POPS:
            pop_rows.append({'population':p,'count':int(len(pop_gid[p])),'indegree_edges':int(indeg[p]),
                             'outdegree_edges':int(outdeg[p]),'n_in_paths':sum(r['target']==p for r in pathway_rows),
                             'n_out_paths':sum(r['source']==p for r in pathway_rows),
                             'isolated_in':bool(indeg[p]==0),'isolated_out':bool(outdeg[p]==0)})
        # Dynamic delivery uses the native source-port observer, aggregated by receptor.
        return {'population_rows':pop_rows,'pathway_rows':pathway_rows,
                'native_cells':len(backend.cells),'native_edges':len(backend.edges),
                'native_pathways':len(backend.pathways),
                'golgi_gap':{'indegree_edges':int(indeg['Golgi_L']),
                             'outdegree_edges':int(outdeg['Golgi_L']),
                             'missing_declared_pathways':['MF_L→Golgi_L','Granule_L→Golgi_L'],
                             'present_declared_pathways':['Golgi_L→Granule_L']}}
    finally:
        backend.close()

def dynamic_summary(raw, target_pops=TARGET_POPS):
    times=np.asarray(raw['spike_times']); gids=np.asarray(raw['spike_ids'])
    pop_counts=raw['receipt']['population_spike_counts']
    ps={p:np.asarray(raw['population_gids'][p],dtype=int) for p in target_pops}
    # Native observer dimensions: [source_kind graph/injected/surrogate, gid, receptor, 7].
    src=raw.get('port_sources',{})
    delivered=np.asarray(src.get('delivered',np.empty((0,0,0,0))))
    arrivals=np.asarray(src.get('arrivals',np.empty((0,0,0,0))))
    rows=[]
    for p,gids_p in ps.items():
        mask=np.isin(gids,gids_p)
        rr={'population':p,'spikes':int(mask.sum()),'firing_rate_hz':float(mask.sum()/raw['duration_ms']*1000),
            'port_positive_bins':{},'port_peak_sum_nS':{},'port_area_nS_ms':{},
            'source_observer_available':bool(delivered.size)}
        if delivered.size:
            a=delivered[:,gids_p,:,:].sum(axis=(0,1))
            for j,port in enumerate(('EX','IN','SLOW')):
                rr['port_positive_bins'][port]=int(a[j,0]); rr['port_peak_sum_nS'][port]=float(a[j,1]); rr['port_area_nS_ms'][port]=float(a[j,2])
        rows.append(rr)
    return {'schema':'dynamic-event-summary/1','scope':'native source-port aggregation, not pathway-specific causal identification',
            'total_spikes':int(len(times)),'population_spike_counts':pop_counts,'rows':rows,
            'golgi_dynamic_negative':{'golgi_spikes':int(pop_counts.get('Golgi_L',0)),
                                      'golgi_input_bins':next((r['port_positive_bins'] for r in rows if r['population']=='Golgi_L'),{})},
            'limitations':['arrivals are receptor aggregated and cannot identify a unique pathway when multiple sources share a port',
                           'positive source-port bins are engineering events, not measured EPSC/IPSC and not biological validation']}

def spontaneous_runs(manifest):
    results=[]; failed=[]
    # Fixed seed/clock grid for a reproducible smoke.  D_sham is retained only as the
    # neutral engineering control and is never interpreted as disease physiology.
    for seed in (23,29):
        for dt in (0.1,0.05):
            for condition in ('H_sham','D_sham'):
                started=time.time()
                try:
                    runner=FullNetworkRunner(manifest, seed=seed, dt_ms=dt, exchange_ms=0.5,
                                             mode='MP', membrane_solver='exponential_midpoint')
                    rec,raw=runner.run_raw(condition,duration_ms=200.0,record_inputs=True)
                    rid=f'{condition}_seed{seed}_dt{str(dt).replace(".","p")}'
                    np.savez_compressed(OUT/(rid+'.events.npz'), spike_times=raw['spike_times'], spike_ids=raw['spike_ids'])
                    receipt=asdict(rec); receipt['population_metrics']=metrics_by_population(raw,200.0)
                    receipt['dynamic_event_summary']=dynamic_summary(raw)
                    receipt['wall_seconds']=time.time()-started
                    receipt['raw_events_path']=str((OUT/(rid+'.events.npz')).relative_to(OUT))
                    results.append(json_safe(receipt))
                except Exception as exc:
                    failed.append({'condition':condition,'seed':seed,'dt_ms':dt,'error_type':type(exc).__name__,'error':str(exc)})
    return results,failed

def passive_and_fi_probe():
    """Engineering intrinsic probes using the native LIF kernel.

    The target cell remains embedded in the fixed graph. Values are therefore
    marked network-engineering probes, not isolated patch recordings.
    """
    def one_run(pop, current_schedule, dt=0.1, duration=400.0):
        b=NeuralCircuit(seed=23,structure_seed=20261219,mode='M0',dt_ms=dt,exchange_ms=0.5,membrane_solver='exponential_midpoint')
        gid=int(b.population_gids(pop)[0]); n=int(round(duration/dt)); v=[]; ts=[]; zero4=np.zeros(4); zero44=np.zeros((4,4)); zero16=np.zeros(len(b.cells));
        try:
            for k in range(n):
                t=k*dt; I=float(current_schedule(t)); dc=zero16.copy(); dc[gid]=I
                b.advance(np.zeros(4),0.0,zero44,zero4,zero4,dc_pA=dc,neural_steps=1)
                v.append(float(b.state(gid)['V_mV'])); ts.append(t+dt)
            st,sg=b.spikes(); spikes=st[sg==gid]
            return np.asarray(ts),np.asarray(v),np.asarray(spikes)
        finally: b.close()
    out={'probe_type':'native_embedded_cell_engineering_probe','seed':23,'dt_ms':0.1,
         'biological_validation':False,'targets':{}}
    for pop in ('Golgi_L','Lat_E_L','PC_L'):
        fi={}
        for I in (0.,50.,100.,150.,200.):
            t,v,s=one_run(pop,lambda _t,I=I:I,duration=300.)
            fi[str(I)]={'spike_count_300ms':int(len(s)),'firing_rate_hz':float(len(s)/0.3),
                        'mean_V_mV_last100':float(np.mean(v[t>=200]))}
        # small pulse for effective R and tau from the same native target
        tb,vb,sb=one_run(pop,lambda t:20.0 if 50<=t<100 else 0.0,duration=250.)
        baseline=float(np.mean(vb[(tb>=20)&(tb<50)])); plateau=float(np.mean(vb[(tb>=80)&(tb<100)]));
        r_mohm=(plateau-baseline)/20.0*1000.0
        # fit 20-80 ms decay after current onset, if positive excursion exists
        fitmask=(tb>=50)&(tb<80); y=vb[fitmask]; tt=tb[fitmask]-50
        y0=baseline; amp=float(y[-1]-y0) if len(y) else 0
        tau=None
        if amp>1e-6:
            z=np.abs(y-y0); keep=(z>0)&(z<abs(amp)*1.2)
            if np.sum(keep)>=3:
                slope=np.polyfit(tt[keep],np.log(z[keep]),1)[0]
                if slope<0: tau=float(-1/slope)
        # rebound after 100 ms hyperpolarization
        tr,vr,sr=one_run(pop,lambda t:-150.0 if t<100 else 0.0,duration=300.)
        rebound=int(np.sum((sr>=100)&(sr<300)))
        out['targets'][pop]={'fi':fi,'effective_input_resistance_MOhm':finite_or_none(r_mohm),
                             'membrane_tau_ms_fit':finite_or_none(tau),'rebound_spikes_100_300ms':rebound,
                             'negative_result_if_none':'undefined when no subthreshold excursion or no rebound events'}
    return out

def model_hierarchy_probe():
    # M0/M1/M2 share a synthetic event axis. M3 is explicitly absent from the
    # current hierarchy and is recorded as a failed requested model, not invented.
    inputs={}
    for name, shift in (('baseline',0.0),('inhibitory',10.0)):
        inputs[name]=ConductanceInput(excitatory_times_ms=tuple(np.arange(10+shift,1000,50)),
                                      inhibitory_times_ms=tuple(np.arange(30+shift,1000,75)),
                                      excitatory_peak_ns=0.8,inhibitory_peak_ns=0.5)
    cmp=compare_model_hierarchy(inputs,config=SimulationConfig(duration_ms=1000.,dt_ms=0.05,seed=23),
                                null_reference_metrics={'rate_hz':10.,'isi_cv':0.8,'cv2':0.3})
    return {'schema':'model-hierarchy-probe/1','models_present':['M0_null','M1_LIF','M2_AdEx'],
            'M0_M1_M2':asdict(cmp),'M3':{'status':'not_implemented_in_current_source','prediction':None,
                                       'parameter_identifiability':None,'stability':None},
            'selection_rule':'no observed targets supplied, therefore no model selected',
            'biological_validation':False}

def main():
    manifest=build_default_manifest()
    architecture=architecture_probe(manifest)
    results,failed=spontaneous_runs(manifest)
    physiology={'schema':'window01-physiology-readout/1','scope':'200 ms synthetic healthy scaffold smoke plus embedded intrinsic probes',
                'global_boundary':{'disease_profile':'SCA_unspecified','real_samples':0,'animal_count':0,'biological_validation':False},
                'runs':results,'failed_runs':failed,'intrinsic_probe':passive_and_fi_probe(),
                'model_hierarchy':model_hierarchy_probe(),
                'independent_recalculation':{'status':'pending_script_recalculation','method':'reload each npz event file and recompute rates/ISI/CV/CV2/pause from integer ticks'}}
    architecture['manifest_snapshot']={k:json.loads(MANIFEST_PATH.read_text())[k] for k in ('schema','model_id','version','seed','dt_ms','registered_core_edges','registered_core_pathways','dynamic_backend_edges','dynamic_backend_pathways','disease_profile','real_samples','animal_count','biological_validation')}
    architecture['input_hashes']={'manifest_v2.json':file_sha(MANIFEST_PATH),'neural_parameters.json':file_sha(PARAM_PATH),
                                  'runner.py':file_sha(SRC/'dn_sca_tus/full_network/runner.py'),
                                  'neural.py':file_sha(SRC/'dn_sca_tus/full_network/backend/neural.py')}
    (OUT/'architecture_probe_receipt.json').write_text(json.dumps(json_safe(architecture),ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    (OUT/'physiology_readout_receipt.json').write_text(json.dumps(json_safe(physiology),ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    cmd=' '.join(map(str,[sys.executable,Path(__file__).name]))
    (OUT/'run_command.txt').write_text(cmd+'\n')
    print(json.dumps({'architecture':architecture['manifest_snapshot'],'n_runs':len(results),'n_failed':len(failed)},ensure_ascii=False))

if __name__=='__main__': main()
