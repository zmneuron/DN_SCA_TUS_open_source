#!/usr/bin/env python3
"""Fixed-tree algebra only. No project imports, no simulator, no network."""
from collections import defaultdict, deque
from itertools import combinations
from decimal import Decimal as D, getcontext
from fractions import Fraction as Q
import csv, hashlib, json, math, pathlib, platform, subprocess, sys

getcontext().prec = 70
REPO = '/root/work/DN_SCA_TUS_full_network_rebuild'
REF = 'ab52ae36e03c229b002e9c0297e48062f7861b08'
S = 'src/dn_sca_tus/full_network/'
R = 'research/full_network_rebuild_20261219/'
T = 'scripts/research/'
OUT = pathlib.Path(sys.argv[1])
OUT.mkdir(exist_ok=False)
def git(*args):
    return subprocess.check_output(['git','-C',REPO,*args])
def get(path):
    assert path.startswith((S,R,T)) and '..' not in path
    return git('show',REF+':'+path)
def save(name, obj):
    (OUT/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False,sort_keys=True,default=str)+'\n')
def table(name, rows):
    with (OUT/name).open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        wr.writeheader()
        wr.writerows(rows)
def fmt(v):
    return format(v,'.17g') if v else '0'
def check(name,ok,**fields):
    tests.append(dict(check=name,pass_check=bool(ok),**fields))
def group_inputs(target,scale):
    return [dict(target=target,member_count=n[target],tau_ms=tau[target],
                 per_cell_relative_peak_sum=str(scale),group_relative_peak_sum=str(n[target]*scale))]
tests=[]
assert git('rev-parse',REF+'^{commit}').decode().strip()==REF
pins=[
 (S+'manifest_v2.json','1-19,20-174,220-1060,1092-1146'),(S+'backend/neural_parameters.json','3-16,39-53,110-179,236-249'),
 (S+'backend/neural.py','193-248'),(S+'backend/neural_kernel.c','125-143,145-198,323-351,379-419,442-475,483-589,615-629'),
 (S+'source_ports.py','53-69,103-159'),(S+'runner.py','168-215,224-277,284-309'),(S+'terminal.py','43-68,70-127'),
 (S+'tus.py','22-31,101-131,156-190,234-289,353-403'),(S+'route_controls.py','12-16,42-75'),
 (T+'audit_network_routes.py','24-45'),(T+'verify_route_archive.py','23-47,140-167'),
 (T+'audit_network_entry.py','24-25'),(T+'audit_network_sources.py','9-29,32-65'),
 (R+'cycle_04/protocol.md','14-15'),(R+'cycle_04/route_peer/README.md','22-37,45-62'),
 (R+'cycle_04/drive_peer2/prereg.md','5-9'),(R+'cycle_04/drive_peer2/addendum.md','3-7'),
 (R+'cycle_04/drive_peer2/README.md','7-29'),(R+'cycle_06/protocol.md','8'),
 (R+'cycle_08/protocol.md','5-18'),(R+'cycle_10/timing_resolution.md','5-7'),
 (R+'final_audit.md','51-53,67,81,129-131,196-198,216-218')]
evidence=[]
for path,lines in pins:
    body=get(path)
    evidence.append(dict(path=path,lines=lines,sha256=hashlib.sha256(body).hexdigest(),size=len(body)))
table('evidence.csv',evidence)
save('version.json',dict(repository=REPO,commit=REF,python=sys.version,executable=sys.executable,
     git=git('--version').decode().strip(),platform=platform.platform(),decimal_precision=getcontext().prec,
     animal_count=0,network_runs=0,biological_validation=False,raw_material_access=False,external_network=False,
     source='git show COMMIT:path, no project imports or model execution'))
manifest=json.loads(get(S+'manifest_v2.json'))
par=json.loads(get(S+'backend/neural_parameters.json'),parse_float=D)
n={g['name']:g['count'] for g in manifest['populations']}
tau={g:D(p[par['membrane_columns'].index('tau_ex_ms')]) for g,p in par['populations'].items()}
routes={x['route']:x['target_populations'] for x in manifest['tus_routes']}
labels=defaultdict(list)
for route,targets in routes.items():
    for t in targets: labels[t].append(route)
check('default_graph',len(n)==22 and len(manifest['pathways'])==50 and sum(n.values())==2576)
check('manifest_vs_neural_N',all(par['populations'][t][0]==n[t] for t in labels))
check('single_shared_target',{t for t in labels if len(labels[t])>1}=={'IO_L'})
edges=[(p['source'],p['target']) for p in manifest['pathways'] if p['peak_nS']>0 and p['edge_count']>0]
def closure(edges,source):
    paths={source:[source]}
    todo=deque([source])
    while todo:
        here=todo.popleft()
        for a,b in edges:
            if a==here and b not in paths:
                paths[b]=paths[here]+[b]
                todo.append(b)
    return paths
io='IO_L'
cfa='CFA_L23E_R'
lat='Lat_E_L'
vl='VL_R'
loc='Lat_I_local_L'
desc=closure(edges,cfa)
anc=closure([(b,a) for a,b in edges],lat)
extra=closure(edges+[(cfa,lat)],cfa)
check('cfa_not_ancestor_of_lat',lat not in desc and cfa not in anc and not set(desc).intersection(anc))
check('cfa_can_reach_vl',vl in desc)
check('io_can_reach_lat',lat in closure(edges,io))
check('synthetic_extra_edge_breaks_separation',lat in extra)
check('single_Lat_to_VL',[(p['source'],p['target']) for p in manifest['pathways'] if p['port']=='LATIN']==[(lat,vl)])
save('reachability.json',dict(default_positive_pathways=len(edges),all_default_pathways=len(manifest['pathways']),
   skipped=[p['name'] for p in manifest['pathways'] if not (p['peak_nS']>0 and p['edge_count']>0)],
   paths_from_cfa=desc,lat_ancestors_including_self=sorted(anc),separation=sorted(set(desc).intersection(anc)),
   fictitious_edge_control_only=extra.get(lat),convention='inclusive group closure and minimal hops, not causal effects or realized paths'))
rows=[]
for t in sorted(labels):
    path=closure(edges,t)
    rows.append(dict(target=t,N=n[t],tau_ex_ms=tau[t],routes='|'.join(labels[t]),
      Lat_E_L_reachable_inclusive=lat in path,Lat_min_hop_chain='>'.join(path.get(lat,[])),
      VL_R_reachable_inclusive=vl in path,VL_min_hop_chain='>'.join(path.get(vl,[]))))
table('targets.csv',rows)
pairs=[]
for a,b in combinations(sorted(labels),2):
    pairs.append(dict(target_A=a,target_B=b,common_labels='|'.join(sorted(set(labels[a])&set(labels[b]))),
         equal_tau=tau[a]==tau[b],equal_N=n[a]==n[b],gain_B_over_A_equal_group_peak=Q(n[a],n[b]),
         equal_group_full_wave_if_group_peak_scaled=tau[a]==tau[b],
         equal_per_cell_and_group_wave=n[a]==n[b] and tau[a]==tau[b]))
table('pairs.csv',pairs)
check('equal_tau_pairs',{frozenset([p['target_A'],p['target_B']]) for p in pairs if p['equal_tau']}=={frozenset([io,cfa]),frozenset([lat,loc])})
check('no_distinct_targets_same_N_and_tau',not any(p['equal_per_cell_and_group_wave'] for p in pairs))
arms=[]
for t in [io,cfa]:
    for scale in [Q(1),Q(n[io],n[cfa])]:
        arms+=group_inputs(t,scale)
table('spatial_2x2.csv',arms)
check('matched_group_cross_diagonal',arms[0]['group_relative_peak_sum']==arms[3]['group_relative_peak_sum'] and tau[io]==tau[cfa])
check('naive_equal_cell_does_not_equal_group',arms[0]['group_relative_peak_sum']!=arms[2]['group_relative_peak_sum'])
# Disjoint pulses, each represented by the current single periodic gate fields.
recipes={'A':(80,60),'B':(50,40)}
WINS={'full':('0','180'),'early':('0','70'),'interior':('70','180'),'before_tail':('0','160.5'),'tail':('160.5','180')}
tol=D('1e-10')
def prepare(h,recipe):
    p,w=recipes[recipe]
    intervals=[(start,min(160,start+w)) for start in range(20,160,p)]
    # Integer-aligned onsets/offsets; right edges t, consumed during [t,t+h).
    assert all(D(x)%h==0 for pair in intervals for x in pair)
    ticks=[j for a,b in intervals for j in range(int(a/h)+1,int(b/h)+1)]
    gaps=[b-a for a,b in zip(ticks,ticks[1:])]
    end=int(180/h)
    active=sum(b-a for a,b in intervals)
    assert active==120 and len(ticks)*h==active
    peak=Q(h)/120
    info=dict(positive_bins=len(ticks),on_ms=active,consumed_peak_sum=peak*sum(j<end for j in ticks),
           positive_bin_peak=peak,time_centroid_ms=Q(sum((a+b)*(b-a) for a,b in intervals),2*active),
           arrival_centroid_ms=Q(sum(ticks),len(ticks))*Q(h),first_tick=ticks[0],last_tick=ticks[-1],
           pending=sum(j>=end for j in ticks),gap_sum_ticks=sum(gaps))
    extra=dict(period_ms=p,width_ms=w,opens=len(intervals),intervals=str(intervals),
             gap_square_sum_ticks2=sum(g*g for g in gaps),
             arrival_sha256=hashlib.sha256(','.join(map(str,ticks)).encode()).hexdigest())
    return ticks,info,extra
def weights(h,tau):
    # F[m] is the suffix of k*r^k for k>m, including dt and normalization.
    # C[m] is the exact continuous alpha tail after discrete impulses.
    E=D(1).exp()
    U=h/tau
    R=(-U).exp()
    rj=D(1)
    f=[]; c=[]
    for j in range(int(180/h)+1):
        f.append(E*U*h*(h/120)*R*rj*(1+j*(1-R))/(1-R)**2)
        c.append(E*tau*(h/120)*rj*(1+U*j))
        rj*=R
    return f,c
def area(weights,ticks,lo,hi):
    return sum((weights[max(0,lo-t)]-weights[max(0,hi-t)] for t in ticks if t<hi),D(0))
def independent(h,tau,ticks):
    # A single numerical scalar convolution for checking the closed form.
    # No cells, no current or events generated. Represent weights by float.
    u=float(h/tau); r=math.exp(-u); gain=float(h/120)
    prev=0.; total=0.; result=[]
    events=set(ticks)
    for t in range(int(180/h)):
        prev+=math.e*gain if t in events else 0.
        total=(total+u*prev)*r
        prev*=r
        result.append(float(h)*total)
    return result
gates=[]; comparisons=[]; values=[]; failures=[]
for h in map(D,['0.1','0.05','0.025']):
    plan={recipe:prepare(h,recipe) for recipe in recipes}
    ta,ia,ea=plan['A']
    tb,ib,eb=plan['B']
    check('same_timing_summaries_'+str(h),ia==ib)
    check('different_schedule_'+str(h),set(ta)!=set(tb) and ea['gap_square_sum_ticks2']!=eb['gap_square_sum_ticks2'])
    for recipe,(ticks,info,extra) in plan.items():
        gates.append(dict(grid_ms=h,recipe=recipe,**info,**extra,unique_ticks_in_only_one=len(set(ticks)-set(ta if recipe=='B' else tb))))
    for constant in sorted({tau[t] for t in labels}):
        pops='|'.join(sorted(t for t in labels if tau[t]==constant))
        F,C=weights(h,constant)
        result={}; precise={}
        for recipe,(ticks,info,extra) in plan.items():
            independent_bins=independent(h,constant,ticks)
            errors=[]
            for window,(start,stop) in WINS.items():
                lo=int(D(start)/h); hi=int(D(stop)/h)
                A=result[recipe,window]=area(F,ticks,lo,hi)
                exact=precise[recipe,window]=area(C,ticks,lo,hi)
                expected=math.fsum(independent_bins[lo:hi])
                err=abs(D(expected)-A)
                errors.append(err)
                consumed=sum(lo<=tick<hi for tick in ticks)
                if window=='tail':
                    check(f'tail_origin_{h}_{constant}_{recipe}',not consumed and A>D('1e-4'))
                values.append(dict(grid_ms=h,tau_ex_ms=constant,targets=pops,recipe=recipe,window=window,start_ms=start,
                   stop_ms=stop,consumed_bins=consumed,consumed_norm_peak=Q(h)*consumed/120,
                   alpha_right_norm_ms=fmt(A),alpha_exact_norm_ms=fmt(exact),recurrent_norm_ms=repr(expected),abs_error_norm_ms=fmt(err)))
            gap1=result[recipe,'full']-result[recipe,'before_tail']-result[recipe,'tail']
            gap2=result[recipe,'full']-result[recipe,'early']-result[recipe,'interior']
            check(f'additivity_and_recurrence_{h}_{constant}_{recipe}',max(*errors,abs(gap1),abs(gap2))<=tol,
                  max_error=fmt(max(*errors,abs(gap1),abs(gap2))))
        for window in WINS:
            A=result['A',window]; B=result['B',window]
            row=dict(grid_ms=h,tau_ex_ms=constant,targets=pops,window=window,A_norm_ms=fmt(A),B_norm_ms=fmt(B),
                 B_minus_A_norm_ms=fmt(B-A),match_le_1e_minus10=abs(B-A)<=tol,
                 exact_B_minus_A_norm_ms=fmt(precise['B',window]-precise['A',window]))
            comparisons.append(row)
            if constant==1 and window in ('full','tail'):
                check(f'primary_equivalence_{h}_{window}',abs(B-A)<=tol)
            elif constant==1 and window=='interior':
                check(f'primary_internal_difference_{h}',abs(B-A)>D('0.001'))
            if window in ('full','tail') and abs(B-A)>tol:
                failures.append(row)
table('gates.csv',gates)
table('areas.csv',values)
table('comparisons.csv',comparisons)
save('failed_matches.json',failures)
save('tests.json',tests)
summary=dict(check_count=len(tests),failed_checks=[row for row in tests if not row['pass_check']],
    unmatched_full_or_tail_sensitivity=len(failures),total_full_or_tail=len([r for r in comparisons if r['window'] in ('full','tail')]),
    max_recurrence_error=fmt(max(D(v['abs_error_norm_ms']) for v in values)),
    equal_tau_pairs=[row for row in pairs if row['equal_tau']],network_runs=0,animal_count=0,biological_validation=False)
save('summary.json',summary)
print(json.dumps(summary,indent=2,default=str))
sys.exit(bool(summary['failed_checks']))
