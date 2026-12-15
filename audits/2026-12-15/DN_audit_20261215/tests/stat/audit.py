"""Retrospective cross-check. Run python3 audit.py from this directory. Stdlib only."""
from pathlib import Path
import csv, json, hashlib, itertools
from statistics import median
from collections import Counter
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
for manifest in ['preregistration.sha256','files.sha256']:
    for line in Path(manifest).read_text().splitlines():
        h,f=line.split('  ')
        assert sha(f)==h,f
assert sha('files.sha256') in Path('preregistration.txt').read_text()
P=Path('input/physiology_v2')
A=P/'adoption_round'
R=A/'rigid_surface/release_swing'
E=R/'walking_unload/elapsed_release'
S=E/'spindle_length'
N=S/'nominal_target'
B=S/'results/batch'
read=lambda p:json.loads(p.read_text())
def rows(p):
    with p.open() as f: return list(csv.DictReader(f))
def ix(data,k):
    out={k(r):r for r in data}
    if len(data)!=len(out):raise ValueError(('duplicate keys',len(data)-len(out)))
    return out
def emit(f,rs):
    with open(f,'w') as h:
        w=csv.DictWriter(h,rs[0].keys(),lineterminator='\n')
        w.writeheader()
        w.writerows(rs)
eq=lambda a,b: abs(float(a)-float(b))<=1e-8
yes=lambda a:{'True':True,'False':False}[a]
def subset(rs,**kw):return [r for r in rs if all(r[k]==v for k,v in kw.items())]
def middle(rs,k):return median(float(r[k]) for r in rs)
def only(rs,k):
    v,=set(r[k] for r in rs)
    return v
report={'frozen_plan':sha('preregistration.txt'),'inputs':sha('files.sha256'),'script':sha('audit.py')}
c=read(A/'cadence_followup/registration.json')['static_absolute']
m=c['margin_mN']
centre=c['centre_mN']
dev=c['development_mouse_F44_mN']
o=read(A/'cadence_followup/results/assess/support.json')['groups']
gait=rows(B/'gait.csv')
grids=read(S/'registration.json')['grids']
byid=lambda r:r['mouse']
am=ix(rows(P/'support/animals.csv'),byid)
bm=ix(rows(P/'state_test/test_animals.csv'),byid)
loads=ix(subset(rows(P/'pc_transfer/mechanical/evidence/animal_loads.csv'),cohort='B'),byid)
fits=ix(subset(rows(A/'public_data/tables/mitrevica_static_mouse_fits.csv'),scope='primary_32_57mm'),byid)
dev_ids={k for k,r in am.items() if r['role']=='development'}
test_ids=set(am)-dev_ids
assert dev_ids==set(fits) and set(loads)==set(bm)
assert all(eq(x,y) for x,y in zip(sorted(dev),sorted(float(r['F44_mN']) for r in fits.values())))
key=lambda r:(r['grid'],r['group'],r['mouse'],r['metric'])
versions={name:ix(rows(d/'results/batch/static_by_mouse.csv'),key) for name,d in [('release',R),('elbow_capacity',R/'elbow_capacity'),('spindle',S)]}
cur=versions['spindle']
btotal=[float(r['height_balanced_median_mN']) for r in loads.values()]
report['static_cohorts']=dict(A_development=sorted(dev_ids),A_test=sorted(test_ids),B=sorted(bm),
    B_intersects_A=sorted(set(am)&set(bm)),B_trials=len(rows(P/'state_test/test_trials.csv')),
    static_rows=len(cur),unique_mice=len({k[2] for k in cur}),unique_mouse_metrics=len({k[1:] for k in cur}),
    B_levels=sorted(set(r['level'] for r in rows(P/'state_test/test_trials.csv'))))
comparison=[]
for ver,table in versions.items():
    common=table.keys()&cur.keys()
    changed=[k for k in common if any(not eq(cur[k][a],table[k][a]) for a in ['animal','margin'])]
    same=set(common)-set(changed)
    comparison.append(dict(version=ver,rows=len(table),same_animal_value_margin=len(same),
        changed_value_or_margin=len(changed),missing=len(cur.keys()-table.keys()),extra=len(table.keys()-cur.keys()),
        overlap_A_mice=len({k[2] for k in common if k[1]=='A'}),overlap_B_mice=len({k[2] for k in common if k[1]=='B'})))
report['earlier_exposure']=comparison
report['new_static_test']=not any(v['same_animal_value_margin'] for v in comparison[:-1])
measures=['left_share_of_fore','fore_share_of_feet','fore_frac','CoMx_mean']
coverage=[]
def assess_absolute(name,grid,x):
    residuals=[abs(r-x) for r in btotal]
    n=sum(r<=m for r in residuals)
    coverage.append(dict(version=name,grid=grid,prediction_mN=x,median_abs_residual_mN=median(residuals),covered=n,
                         total=len(residuals),median_within_dev=min(dev)<=x<=max(dev)))
assess_absolute('constant_development_centre','all',centre)
for ver,table in versions.items():
    for grid in grids:assess_absolute(ver,grid,float(only(subset(table.values(),metric='F44_mN',grid=grid),'model')))
report['constant_control']=dict(margin_mN=m,all_cover_range_mN=[max(btotal)-m,min(btotal)+m],
    absolute_constant_gate=coverage[0]['covered']>len(btotal)/2 and coverage[0]['median_within_dev'],
    distinguish_by_hit_count=any(coverage[0]['covered']<r['covered'] for r in coverage if r['version']=='spindle'))
emit('static_control.csv',coverage)
gates=[]
for grid in grids:
    vals=subset(gait,grid=grid)
    reported,=subset(rows(B/'static_acceptance.csv'),grid=grid)
    q=middle(vals,'quiet_force_mN')
    ref=o[grid+'_original_seeds']['quantities']
    within=set(bm)
    counts={}
    gates_ok=[]
    for metric in ['F44_mN']+measures:
        group='A' if metric in measures[:2] else 'B'
        animals=loads if metric=='F44_mN' else (am if group=='A' else bm)
        expected='height_balanced_median_mN' if metric=='F44_mN' else metric
        pred=q if metric=='F44_mN' else middle(vals,metric)
        margin=m if metric=='F44_mN' else ref[metric]['margin']
        lo,hi=(min(dev),max(dev)) if metric=='F44_mN' else ref[metric]['development_range']
        inside=all(lo<=float(v['quiet_force_mN' if metric=='F44_mN' else metric])<=hi for v in vals)
        covered=set()
        ids=test_ids if group=='A' else set(bm)
        for mouse in ids:
            row=cur[(grid,group,mouse,metric)]
            ani=float(animals[mouse][expected])
            fit=abs(ani-pred)<=margin
            assert eq(row['animal'],ani) and eq(row['margin'],margin) and eq(row['model'],pred) and fit==yes(row['within'])
            if fit:covered.add(mouse)
        if metric in measures[2:]:within &= covered if inside else set()
        counts[metric]=len(covered)
        gates_ok.append(inside and len(covered)>len(ids)/2)
    passes=all(gates_ok) and len(within)>len(bm)/2 and all(int(v['quiet_zero_frames'])==0 for v in vals)
    assert eq(q,reported['model_median_mN']) and counts['F44_mN']==int(reported['mice_covered_F44']) and len(within)==int(reported['joint_B_shares']) and passes==yes(reported['passed'])
    gates.append(dict(grid=grid,counts=counts,joint_B_shares=len(within),outside_B=sorted(set(bm)-within),passed=passes))
report['static_crosscheck']=gates
# Registered branch pairings. Keep empirical and simulated units separate.
reg=read(S/'registration.json')
nset=read(N/'design.json')['settings']
fields=['grids','seeds','amplitudes_mm']
assert all(set(reg[k])==set(nset[k]) for k in fields)
keys=sorted(itertools.product(*(reg[k] for k in fields)))
trial_key=lambda r:(r['grid'],int(r['seed']),float(r['amplitude_mm']))
def trial(row):
    alt='td0_rung' in row
    return dict(start=int(row['td0_rung' if alt else 'start_rung']),target=int(row['target_rung' if alt else 'target']),
        first=int(row['td1_rung' if alt else 'first_rung']) if yes(row['reloaded']) else None,hit=yes(row['hit']),
        reloaded=yes(row['reloaded']),error=float(row['error_mm']) if row['error_mm'] else None,
        latency=float(row['latency_ms']) if row['latency_ms'] else None,
        td0=float(row['td0_t_ms' if alt else 'td0_ms']),foot=float(row['paw_travel_mm' if alt else 'foot_displacement_mm']),
        goal=float(row['target_travel_mm' if alt else 'target_displacement_mm']),
        actual=yes(row['actual_motion']) if not alt else None,
        prefix=row.get('prefix_sha256'))
tb=rows(N/'record/trials.csv')
sets={'parent':rows(E/'results/batch/trials.csv'),'spindle':rows(B/'trials.csv'),
    **{arm:subset(tb,arm=arm) for arm in nset['arms']}}
assert sum(len(sets[arm]) for arm in nset['arms'])==len(tb)
cases={ver:{k:trial(v) for k,v in ix(rs,trial_key).items()} for ver,rs in sets.items()}
for version,d in cases.items():
    assert sorted(d)==keys
    for k,r in d.items():
        assert r['target']==r['start']+2 and r['hit']==(r['first']==r['target'])
        if r['actual'] is not None:assert r['actual']==(k[2]!=0)
for k in keys:
    a,b=cases['native'][k],cases['spindle'][k]
    for col in ['start','target','first','hit','reloaded','error','latency','td0','foot','goal']:
        assert eq(a[col],b[col]),(k,col,a[col],b[col])
summ=[]
contrasts=[]
per_history=[]
for ver,d in cases.items():
    for label,selected in [('all',keys),('real',[k for k in keys if k[2]]),('sham',[k for k in keys if not k[2]]),
        ('positive',[k for k in keys if k[2]>0]),('negative',[k for k in keys if k[2]<0])]+[(g,[k for k in keys if k[0]==g]) for g in grids]:
        rs=[d[k] for k in selected]
        summ.append(dict(version=ver,stratum=label,n=len(rs),reloaded=sum(r['reloaded'] for r in rs),hits=sum(r['hit'] for r in rs),
            actual_moves=sum(r['actual'] for r in rs) if rs[0]['actual'] is not None else None,missing_error=sum(r['error'] is None for r in rs),
            median_abs_mm=median(abs(r['error']) for r in rs if r['error'] is not None)))
    for g,s in sorted({k[:2] for k in keys}):
        ranks=[d[g,s,a] for a in [-1.5,0,1.5]]
        assert len({r['td0'] for r in ranks})==len({r['start'] for r in ranks})==len({r['prefix'] for r in ranks})==1
        sham=ranks[1]
        per_history.append(dict(version=ver,grid=g,seed=s,prefix=sham['prefix'],td0=sham['td0'],start=sham['start'],
            target=sham['target'],negative_rung=ranks[0]['first'],sham_rung=sham['first'],positive_rung=ranks[-1]['first'],
            hits=sum(r['hit'] for r in ranks)))
        for amp in [-1.5,1.5]:
            real=d[g,s,amp]
            contrasts.append(dict(version=ver,grid=g,seed=s,amp=amp,real_minus_sham_hit=int(real['hit'])-int(sham['hit']),
                first_changed=real['first']!=sham['first'],real_minus_sham_latency_ms=real['latency']-sham['latency'],
                real_minus_sham_error_mm=real['error']-sham['error']))
emit('strata.csv',summ)
emit('histories.csv',per_history)
emit('contrasts.csv',contrasts)
pairs=[]
for first,second in [('parent','spindle'),('native','nominal')]:
    for k in keys:
        a=cases[first][k]
        b=cases[second][k]
        pairs.append(dict(first=first,second=second,grid=k[0],seed=k[1],amp=k[2],real=k[2]!=0,
            start_changed=a['start']!=b['start'],target_changed=a['target']!=b['target'],first_changed=a['first']!=b['first'],
            hit_delta=int(b['hit'])-int(a['hit']),error_delta_mm=b['error']-a['error'],latency_delta_ms=b['latency']-a['latency']))
emit('between_versions.csv',pairs)
def summary(ver,label):
    r,=subset(summ,version=ver,stratum=label)
    return r
est={}
for ver,d in cases.items():
    changes=subset(contrasts,version=ver)
    relevant=subset(pairs,second=ver)
    est[ver]=dict(prefix_counts=sorted(Counter(r['prefix'] for r in d.values()).values()) if ver in ['parent','spindle'] else None,
        real_minus_sham_hit_counts=dict(Counter(str(r['real_minus_sham_hit']) for r in changes)),
        first_rung_changed_real_vs_sham=sum(r['first_changed'] for r in changes))
    if relevant:
        est[ver]['vs_previous']={k:sum(r[k] for r in relevant) for k in ['start_changed','target_changed','first_changed','hit_delta']}
        est[ver]['vs_previous']['sham_hit_delta']=sum(r['hit_delta'] for r in relevant if not r['real'])
        est[ver]['vs_previous']['real_hit_delta']=sum(r['hit_delta'] for r in relevant if r['real'])
report['behavior']=est
shift=est['spindle']['vs_previous']
report['specific_to_post_perturbation']=shift['sham_hit_delta']<=0 and shift['start_changed']==0
clockcheck={}
for ver in ['native','nominal','spindle']:
    source=rows(B/'clock.csv') if ver=='spindle' else subset(rows(N/'record/clocks.csv'),arm=ver)
    ok=[]
    for s,a in sorted({k[1:] for k in keys}):
        l,r=cases[ver]['base',s,a],cases[ver]['fine',s,a]
        same=all(l[x]==r[x] for x in ['start','target','first']) and l['reloaded'] and r['reloaded']
        du=r['error']-l['error']
        dt=r['latency']-l['latency']
        passed=same and abs(du)<=1 and abs(dt)<=10
        stored,=[h for h in source if int(h['seed'])==s and float(h.get('amp',h.get('amplitude_mm')))==a]
        assert yes(stored['passed'])==passed
        ok.append(passed)
    clockcheck[ver]=dict(passed=sum(ok),pairs=len(ok))
report['clock']=clockcheck
def video(ver):
    row,=subset(contrasts,version=ver,grid='fine',seed=18041,amp=1.5)
    return row['real_minus_sham_latency_ms']
report['nominal_forecast']=dict(fine18042_positive_same_as_sham=cases['nominal']['fine',18042,1.5]['first']==cases['nominal']['fine',18042,0]['first'],
    video_native_ms=video('native'),video_nominal_ms=video('nominal'),video_less_than_half=abs(video('nominal'))<abs(video('native'))/2)
rules=dict(reload12=summary('nominal','all')['reloaded']==12,moved8=summary('nominal','real')['actual_moves']==8,
    hit_at_least_7=summary('nominal','all')['hits']>=7,both_have_hits=all(summary('nominal',g)['hits']>0 for g in grids),
    clock_above_0=clockcheck['nominal']['passed']>0)
for g in grids:rules[g+'_abs_delta_le1mm']=summary('nominal',g)['median_abs_mm']-summary('native',g)['median_abs_mm']<=1
report['nominal_selection']=dict(rules=rules,passed=all(rules.values()))
# Eligible natural wheel intervals.
folder=N/'animal'
roster=rows(folder/'recordings.csv')
sel=subset(rows(folder/'intervals.csv'),window='250ms')
official=ix(subset(rows(folder/'by_mouse.csv'),window='250ms'),lambda r:r['animal'])
assert len(ix(roster,lambda r:r['trial']))==len(roster)
assert len(ix(sel,lambda r:(r['trial'],r['confirm_frame'],r['next_confirm_frame'])))==len(sel)
for record in roster:assert len(subset(sel,trial=record['trial']))==int(record['optical_intervals'])
mice=sorted({r['animal'] for r in roster})
assert sorted(official)==mice
table=[]
for k in mice:
    allr=subset(sel,animal=k)
    eligible=subset(allr,eligible_speed='True')
    scored=subset(eligible,within_interval='True')
    row=dict(animal=k,all_intervals=len(allr),eligible_speed=len(eligible),scored=len(scored))
    for version in ['nominal','pre500']:
        errors=[abs(float(r[version+'_error_mm'])) for r in scored]
        row[version+'_med_abs_mm']=median(errors) if errors else None
    for field,v in row.items():
        if field=='animal':continue
        assert (v is None and official[k][field]=='') or eq(v,official[k][field])
    table.append(row)
emit('animal_250ms.csv',table)
valid=[r for r in table if r['scored']]
report['animal_250ms']=dict(trials=len(roster),mice=len(mice),intervals=len(sel),
    speed_eligible=sum(r['eligible_speed'] for r in table),scored=sum(r['scored'] for r in table),
    scored_mice=len(valid),missing_mice=[r['animal'] for r in table if not r['scored']])
for version in ['nominal','pre500']:
    fails=[r['animal'] for r in valid if r[version+'_med_abs_mm']>1.5]
    report['animal_250ms'][version]=dict(within=len(valid)-len(fails),failed=fails,passed=bool(valid and not fails))
with open('audit_result.json','w') as f:json.dump(report,f,indent=2,allow_nan=False)
print('Completed. Results include failed comparisons. No model simulation.')
