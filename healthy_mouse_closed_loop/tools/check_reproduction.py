"""Compare two independently executed batches, then audit terminal replay from primary data."""
import argparse
import csv
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def fingerprint(p):
    h=sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()

def audit_timing(new):
    data=load(new/'timing_replay.json')
    out=[]
    for seed in (101,102,103):
        run=new/f's{seed}_MP_pos2_base'
        graph=(run/load(run/'run.json')['graph']).resolve()
        with (graph/'cells.csv').open() as f: gids={int(r['gid']) for r in csv.DictReader(f) if int(r['candidate_Lat_to_VL'])}
        with (graph/'pathways.csv').open() as f:
            lat=next(r for r in csv.DictReader(f) if r['name']=='Lat_to_VL')
        with gzip.open(graph/'edges.csv.gz','rt') as f:
            degree=Counter(int(r['source_gid']) for r in csv.DictReader(f) if r['path_id']==lat['path_id'])
        ev=load(run/'raw/events.json');onset=ev['td0']['confirm_ms'];pitch=load(run/'config_used.json')['protocol']['rung_pitch_mm']
        source_sha=fingerprint(run/'raw/signals.npz')
        with np.load(run/'raw/signals.npz') as f:
            t=f['spike_time_ms'];a,b=np.searchsorted(t,[onset,onset+120],side='right')
            offsets=np.rint((t[a:b]-onset)*10).astype(int); active=f['spike_gid'][a:b]
        controls={r['condition']:r for r in data['cases'] if r['seed']==seed}
        assert set(controls)=={'identity','packet','common_delay','disperse'}
        native={g:offsets[active==g] for g in gids}
        win={g:v[(v>=31)&(v<=1030)] for g,v in native.items()}
        summary={}
        for mode,r in controls.items():
            assert r['donor_raw_sha256']==source_sha
            actual={int(g):np.array(t,dtype=int) for g,t in r['source_ticks_0p1ms'].items()}
            assert set(actual)==gids
            for g,v in actual.items():
                reference=win[g]
                if mode=='identity': assert np.array_equal(v,native[g])
                elif mode=='packet': assert np.array_equal(v,reference)
                elif mode=='common_delay': assert np.array_equal(v,reference+120)
                else: assert np.array_equal((v-31)//200,(reference-31)//200)
            count=sum(map(len,actual.values()))
            dose=sum(len(v)*degree[g]*float(lat['peak_nS']) for g,v in actual.items())
            pool=Counter(tick for v in actual.values() for tick in v)
            coincidences=sum(n*(n-1)//2 for n in pool.values())
            assert (count,dose,coincidences)==(r['source_count'],r['received_peak_sum_nS'],r['coincident_pairs_exact_tick'])
            td=r['td1']; err=None if td is None else td['x_mm']-td['wheel_mm']-ev['target_rung']*pitch
            assert (err==r['error_mm']) or (err is not None and abs(err-r['error_mm'])<1e-10)
            if mode=='identity': assert r['native_mismatched_motor_blocks']==0 and r['max_x_diff_native_mm']<2e-5 and td==ev['td1']
            summary[mode]=dict(source_count=count,delivered_weight_nS=dose,exact_tick_pairs=int(coincidences),error_mm=err,
                              identity_mismatched_motor_blocks=r['native_mismatched_motor_blocks'] if mode=='identity' else None)
        out.append(dict(seed=seed,conditions=summary))
    return out

def compare_runs(first,second):
    runs={p.parent.name for p in first.glob('s*/run.json')}
    assert len(runs)==70 and runs=={p.parent.name for p in second.glob('s*/run.json')}
    records=[]
    for name in sorted(runs):
        roots=[root/name for root in (first,second)]
        rr=[load(p/'run.json') for p in roots]
        assert rr[0]['run_id']==rr[1]['run_id']==name
        assert rr[0]['started_at_utc']<rr[1]['started_at_utc']
        cf=[load(p/'config_used.json') for p in roots]
        def effective(c):
            return {k:v for k,v in c.items() if k not in ('source_sha256','motor_donor')}
        assert effective(cf[0])==effective(cf[1])
        paths=list(rr[0]['raw_sha256'])
        assert set(paths)==set(rr[1]['raw_sha256']) and len(paths)==4
        matching={}
        for file in paths:
            a,b=(fingerprint(p/file) for p in roots)
            assert a==b==rr[0]['raw_sha256'][file]==rr[1]['raw_sha256'][file],(name,file)
            matching[file]=a
        records.append(dict(run_id=name,first_start_utc=rr[0]['started_at_utc'],second_start_utc=rr[1]['started_at_utc'],
                            raw_hashes_both=matching))
    return records

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--first-results',type=Path);p.add_argument('--results',type=Path,default=ROOT/'results');p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    r=dict(replay=audit_timing(a.results))
    if a.first_results:
        r['runs']=compare_runs(a.first_results,a.results);r['matched_runs']=len(r['runs'])
        r['raw_files_compared']=sum(len(k['raw_hashes_both']) for k in r['runs'])
    a.out.write_text(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
