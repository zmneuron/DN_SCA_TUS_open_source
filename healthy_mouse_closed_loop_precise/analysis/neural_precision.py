"""Fixed-window right-VL readout, paired control, and prospective directional transfer."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np

from analysis.metrics import load_json, read_cells
from model.run import ROOT, dump

def features(times,gids,units,anchor):
    """Assign left-closed right-open post-TD windows in the native neural clock."""
    start,end=np.searchsorted(times,[anchor-100,anchor+150],side='left')
    t=times[start:end]-anchor
    ids=gids[start:end]
    ix=np.searchsorted(units,ids)
    valid=(ix<len(units)) & (units[np.minimum(ix,len(units)-1)]==ids)
    t=t[valid]; ix=ix[valid]
    counts=np.zeros((len(units),20),dtype=np.uint16)
    near=(t>=-100)&(t<100)
    np.add.at(counts,(ix[near],np.floor((t[near]+100)/10).astype(int)),1)
    first=np.full(len(units),20.)
    early=(t>=0)&(t<20)
    np.minimum.at(first,ix[early],t[early])
    return dict(occupancy=counts>0,number=counts,first=first,
                histogram5ms=np.histogram(t[(t>=0)&(t<150)],np.arange(0,151,5))[0])

def summarize_neural(run):
    config=load_json(run/'config_used.json')
    ev=load_json(run/'raw/events.json')['td0']
    row=dict(id=run.name,seed=config['seed'],mode=config['mode'],amp=config['amplitude_mm'],
             grid=config['clock_grid'],control=config['control'],anchor_ms=None,units=None,features=None)
    if ev is None:return row
    cells=read_cells(run)
    units=np.array(sorted(int(c['gid']) for c in cells if c['population']=='VL_R'),int)
    if not len(units):raise ValueError("No right VL units")
    row.update(units=units,anchor_ms=ev['confirm_ms'])
    with np.load(run/'raw/signals.npz',allow_pickle=False) as z:
        row['features']=features(z['spike_time_ms'],z['spike_gid'],units,row['anchor_ms'])
    return row

def rms(a):
    return float(np.sqrt(np.mean(a.astype(float)**2)))

def compare(row,ref):
    raw=row['features'];zero=ref['features']
    out={k:v for k,v in row.items() if k not in ('units','features')}
    fields=('any100','bin10_occupancy','bin10_delta_occupancy','pre_symmetric_difference_rms',
            'post_symmetric_difference_rms','paired_count_diff','first20_restricted_mean_ms',
            'first20_abs_diff_ms','first20_no_response_fraction','histogram5ms_delta')
    if raw is None or zero is None:
        out.update({k:None for k in fields})
        return out
    if row['anchor_ms']!=ref['anchor_ms'] or not np.array_equal(row['units'],ref['units']):
        raise ValueError("Mismatched causal history or unit IDs")
    pre=raw['occupancy'][:,:10];post=raw['occupancy'][:,10:];zb=zero['occupancy']
    signed=post.astype(int)-zb[:,10:].astype(int)
    out.update(any100=float(post.any(axis=1).mean()),bin10_occupancy=post.mean(axis=0).tolist(),
               bin10_delta_occupancy=signed.mean(axis=0).tolist(),
               pre_symmetric_difference_rms=rms(pre!=zb[:,:10]),post_symmetric_difference_rms=rms(signed),
               paired_count_diff=int(raw['number'][:,10:].sum())-int(zero['number'][:,10:].sum()),
               first20_restricted_mean_ms=float(raw['first'].mean()),
               first20_abs_diff_ms=float(np.mean(abs(raw['first']-zero['first']))),
               first20_no_response_fraction=float(np.mean(raw['first']>=20)),
               histogram5ms_delta=(raw['histogram5ms']-zero['histogram5ms']).tolist())
    return out

def evaluate(rows,dev,hold,dev_amp,hold_amp):
    picked={(r['seed'],r['amp']):r for r in rows if r['mode']=='MP' and r['control']=='live' and r['grid']=='base' and r['any100'] is not None}
    def contrast(seed,amp,key):
        if (seed,amp) not in picked or (seed,-amp) not in picked:return None
        return np.atleast_1d(picked[(seed,amp)][key])-np.atleast_1d(picked[(seed,-amp)][key])
    evaluation={}
    for key in ('any100','bin10_occupancy'):
        training=[contrast(s,dev_amp,key) for s in dev]
        complete=[v for v in training if v is not None]
        if not complete:
            evaluation[key]=dict(assessable=False);continue
        weight=np.mean(complete,axis=0)
        scores=[];values=[]
        for seed in hold:
            diff=contrast(seed,hold_amp,key)
            score=None if diff is None else float(np.dot(weight,diff))
            scores.append(dict(seed=seed,score=score))
            if score is not None:values.append(1. if score>1e-12 else 0. if score< -1e-12 else .5)
        evaluation[key]=dict(weight=weight.tolist(),scores=scores,n_dev=len(complete),n_test=len(values),
                             correct_equivalents=sum(values),paired_accuracy=float(np.mean(values)) if values else None)
    evaluated=[r for r in rows if r['seed'] in hold and r['grid']=='base' and r['control']=='live' and r['any100'] is not None]
    frac=np.array([f for r in evaluated for f in r['bin10_occupancy']])
    val=np.sum((frac>.05)&(frac<.95))
    paired=[r for r in evaluated if r['amp']!=0]
    return dict(direction=evaluation,interior_bin_fraction=float(val/len(frac)) if len(frac) else None,
                interior_bins=int(val),total_bins=len(frac),n_held_rows=len(evaluated),
                assigned_perturbed=len(paired),rows_with_increment=sum(r['post_symmetric_difference_rms']>r['pre_symmetric_difference_rms'] for r in paired),
                rows_with_pretrigger_disagreement=sum(r['pre_symmetric_difference_rms']!=0 for r in evaluated),
                historic_at_ceiling=sum(r['any100']==1. for r in evaluated))

def plot(result,png):
    from .style import setup
    setup()
    import matplotlib.pyplot as plt
    rows=result['cases']; dev=result['development_seeds'];hold=result['confirmation_seeds']
    arm=max(result['confirmation_mm'])
    select=[r for r in rows if r['seed'] in hold and r['control']=='live' and r['grid']=='base' and r['mode']=='MP' and r['amp']==arm and r['bin10_occupancy'] is not None]
    fig,axs=plt.subplots(1,2,figsize=(10.7,4),layout='constrained')
    for r in select:
        axs[0].plot(np.arange(5,100,10),r['bin10_occupancy'],'.-',ms=4,label=str(r['seed']))
    axs[0].set(xlabel='左前足承重确认后（ms）',ylabel='10 ms 内至少放电一次的 VL 单元比例',ylim=(-.02,1.05))
    axs[0].axhline(1,c='#777',ls='--',lw=.9,label='100 ms 满响应参照')
    axs[0].legend(ncol=2,fontsize=8,title='新计算种子',title_fontsize=9)
    for i,s in enumerate(hold):
        rows_s=[r for r in rows if r['seed']==s and r['mode']=='MP' and r['control']=='live' and r['grid']=='base' and r['amp'] in (-arm,arm) and r['post_symmetric_difference_rms'] is not None]
        if rows_s:axs[1].plot([r['amp'] for r in sorted(rows_s,key=lambda x:x['amp'])],[r['post_symmetric_difference_rms'] for r in sorted(rows_s,key=lambda x:x['amp'])],'o-',ms=4,label=str(s))
    axs[1].set(xlabel='扰动位移（mm）',ylabel='10 ms 单元放电状态与零条件的差异 RMS',xticks=[-arm,arm])
    axs[1].axhline(0,c='#777',lw=.7)
    fig.suptitle('同一批丘脑细胞逐窗保留响应差异')
    fig.savefig(png,dpi=165,bbox_inches='tight');plt.close(fig)

def build(root,output):
    cfg=load_json(root/'model/config/model.json')
    runs=[p for p in sorted((root/'results').glob('s[0-9]*')) if (p/'run.json').is_file()]
    if not runs:raise ValueError('No completed trials')
    base={}
    for p in runs:
        c=load_json(p/'config_used.json')
        if c['amplitude_mm']==0 and c['control']=='live':
            z=summarize_neural(p);base[(z['seed'],z['mode'],z['grid'])]=z
    out=[]
    for p in runs:
        cfg_run=load_json(p/'config_used.json')
        key=(cfg_run['seed'],cfg_run['mode'],cfg_run['clock_grid'])
        if key not in base:continue
        r=base[key] if p.name==base[key]['id'] else summarize_neural(p)
        out.append(compare(r,base[key]))
    dev=cfg['development_seeds'];hold=cfg['confirmation_seeds']
    result=dict(development_seeds=dev,confirmation_seeds=hold,confirmation_mm=cfg['confirmation_mm'],
                criteria=evaluate(out,dev,hold,max(cfg['development_mm']),max(cfg['confirmation_mm'])),cases=out)
    output.mkdir(exist_ok=True,parents=True)
    dump(output/'vl_precision.json',result);plot(result,output/'vl_precision.png')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--out',type=Path,default=ROOT/'analysis/output')
    a=p.parse_args();r=build(a.root.resolve(),a.out.resolve());print(json.dumps(r['criteria'],indent=2))
