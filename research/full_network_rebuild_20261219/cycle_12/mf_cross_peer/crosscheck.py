"""Offline cross-check of the 32 prespecified archives. No solver or project imports."""
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import itertools
import math
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

REV = '14ef962680688f590270b9c7c7be3dd5f627e570'
ROOT = Path('/root/work/DN_SCA_TUS_full_network_rebuild')
FOLDER = 'research/full_network_rebuild_20261219/'
HERE = ROOT / FOLDER / 'cycle_12/mf_cross_peer'
assert __debug__ and Path.cwd() == ROOT and Path(__file__).resolve().parent == HERE
if not __debug__ or sys.argv[1:] not in ([], ['--check']):
    raise SystemExit('Use Python without optimization, optionally with --check')
OLD = {'1111':'intact','0111':'drop_direct_MF_PC','1100':'drop_relay_PC','0100':'drop_both_MF_PC'}
FACTORS = [['mossy_fibers_to_purkinje'],['MF_to_Granule'],['Granule_to_PC'],['Basket_to_PC','Stellate_to_PC']]
BITS = [f'{j:04b}' for j in range(16)]
BGS = ['rest','driven']
# Frozen GID order, sizes, release and cell constants from the first source review.
POPS = 'MF_L Granule_L Golgi_L Basket_L Stellate_L PC_L Lat_E_L Lat_I_local_L Lat_I_NO_L IO_L IPN_L RF_BS VL_R TRN_R CFA_L23E_R CFA_L5ET_R CFA_L6CT_R CFA_I_R SpIN MN Ia Skin'.split()
N = [100,1000,50,36,36,360,225,37,112,112,12,16,64,16,64,32,32,32,64,128,32,16]
starts = np.cumsum([0]+N)
SL = {g:slice(int(a),int(b)) for g,a,b in zip(POPS,starts,starts[1:])}
REL = ['Granule_L','Basket_L','Stellate_L']
TOPOLOGY = '7b261bf52943237dd1ddf03eb1ea699381bae6c20954e3ad1c0d51ecfa634473'
FILES = {}
PC_EX = {}
def raw(relative):
    data = subprocess.check_output(['git','--no-optional-locks','cat-file','blob',REV+':'+FOLDER+relative],cwd=ROOT)
    FILES[relative] = sha256(data).hexdigest()
    return data

def hash_array(x):
    return sha256(np.ascontiguousarray(x).tobytes()).hexdigest()

def save(name, data):
    path = HERE / name
    if sys.argv[1:] or path.exists():
        assert path.read_bytes() == data.encode(), name
    else:
        with path.open('xb') as file: file.write(data.encode())

def table(name, rows):
    buf = StringIO()
    writer = csv.DictWriter(buf, list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    save(name+'.csv', buf.getvalue())

def read(bg, bits):
    if bits in OLD:
        tag = OLD[bits]
        prefix = f'cycle_02/lat_v2/{tag}_{bg}_20261219_0.1_2000'
        rec = json.loads(raw(prefix+'.json'))
        assert rec['key']==tag and rec['driven']==(bg=='driven')
        r, archive = rec['receipt'], prefix+'.npz'
    else:
        prefix = 'cycle_12/mf_01/'+bg+'_'+bits+'/'
        r, archive = json.loads(raw(prefix+'record.json')), prefix+'ports.npz'
    assert r['condition']=='D_sham' and r['disease_profile']=='SCA_unspecified' and r['mode']=='MP'
    assert (r['duration_ms'],r['dt_ms'],r['exchange_ms'])==(2000,.1,.5)
    assert r['behavior']['incomplete'] and r['behavior']['valid_steps']==0
    assert r['animal_count']==0 and r['biological_validation'] is False and r['tus_route']=='sham'
    assert r['dynamic_backend_cells']==2576 and r['dynamic_backend_edges']==70876 and r['dynamic_backend_pathways']==50
    g=r['graph']
    assert g['verified'] and g['topology_sha256']==TOPOLOGY and g['structure_seed']==r['seed']==20261219
    expected = {k:0 for flag,names in zip(bits,FACTORS) if flag=='0' for k in names}
    assert r['overrides']['pathways']==expected and not r['overrides']['intrinsic']
    assert not expected or r['evidence_label']=='hypothesis'
    with np.load(BytesIO(raw(archive)),allow_pickle=False) as z:
        e = z['events']
        assert e.dtype=='<i4' and e.shape==(r['n_spikes'],2) and hash_array(e)==r['spike_sha256']
        t,gid = e.T
        assert t[0]>0 and t[-1]<=20000 and gid.min()>=0 and gid.max()<2576
        assert np.all(np.diff(t.astype(np.int64)*2576+gid)>0)
        count = np.bincount(gid,minlength=2576)
        assert {p:int(count[s].sum()) for p,s in SL.items()}==r['population_spike_counts']
        if bits in OLD:
            for lo,hi in [(0,1000),(1000,2000),(0,2000)]:
                lat=np.bincount(gid[(t>lo*10)&(t<=hi*10)],minlength=2576)[SL['Lat_E_L']]
                assert np.array_equal(lat,z[f'lat_{lo}_{hi}_spike_count'])
            return e, r, None
        assert r['numerics']['membrane_solver']=='euler' and r['numerics']['updates_over_one']==0
        assert g['native_initial_state_verified'] and r['waveform_drive'] is None
        clock=r['command_clock']
        assert clock['ticks']==20000 and clock['held_steps']==5 and clock['dt_ms']==.1
        assert clock['native_events_verified']==len(e) and not clock['generated_feedback']
        assert clock['sampling']==('constant_zero' if bg=='rest' else 'exchange_hold')
        po=r['port_observation'];sp=po['source_split']
        assert (po['start_ms'],po['stop_ms'])==(1000,2000) and (sp['start_tick'],sp['stop_tick'])==(10000,20000)
        assert sp['arrival_sources']==['graph','injected'] and sp['arrival_ports']==['ex','in','slow','latin']
        assert sp['arrival_columns']==['positive_count','sum_peaks_nS']
        a,d,s=z['arrivals'],z['delivered'],z['stats']
        assert hash_array(a)==sp['arrivals_sha256'] and hash_array(d)==sp['delivered_sha256'] and hash_array(s)==po['stats_sha256']
        assert np.array_equal(d[0],s) and not d[1:].any() and not a[1].any()
        PC_EX[bg,bits]=a[0,SL["PC_L"],0].copy()
        counts=a[0,:,:,0].astype(np.int64)
        assert np.array_equal(a[0,:,:,0],counts) and counts.min()>=0
        assert not counts[SL['Golgi_L']].any()
        if bits[1]=='0':
            assert not a[:,SL['Granule_L']].any() and not d[:,SL['Granule_L']].any()
        if bits[3]=='0':
            assert not counts[SL['PC_L'],1].any()
        return e,r,counts

def raster(e, groups):
    mask=np.zeros(2576,bool)
    for p in groups: mask[SL[p]]=True
    return e[mask[e[:,1]]]

def rate_metrics(e, lo, hi):
    x = e[(e[:,0]>lo)&(e[:,0]<=hi)]
    t,g=x.T
    ct=np.bincount(g,minlength=2576)
    seq=t[np.argsort(g,kind='stable')]
    ends=np.cumsum(ct)
    gap=np.diff(seq).astype(float)
    take=np.flatnonzero(ct>=3)
    # Per-GID sample ISI CV and local CV2 on within-window consecutive gaps.
    cv=np.full(2576,np.nan);cv2=cv.copy()
    for i in take:
        h=gap[ends[i]-ct[i]:ends[i]-1]
        cv[i]=h.std(ddof=1)/h.mean()
        cv2[i]=np.mean(2*np.abs(np.diff(h))/(h[1:]+h[:-1]))
    return ct,cv,cv2

def mean(x):
    return float(x.mean()) if len(x) else None

def verify_constant(e):
    # Analytical threshold times for independent cells. No numerical integration.
    draws=np.random.default_rng(np.random.SeedSequence(20261219,spawn_key=(0,))).random((1100,2))[100:]
    bias=180*(1+(-.025+.05*draws[:,0]))
    init=-70+20*draws[:,1]
    veq=-70+bias/8
    def hit(v):
        n=np.log((-50-veq)/(v-veq))/np.log(.99)
        return np.ceil(n).astype(np.int64),float(np.min(np.abs(n-n.round())))
    first,m1=hit(init);reset,m2=hit(-62)
    period=20+reset
    assert np.min(veq)>-50
    out=[]
    self_raster=raster(e,['Granule_L'])
    ordered=self_raster[np.argsort(self_raster[:,1],kind='stable')]
    for idx in range(1000):
        gid=idx+100
        actual=ordered[np.searchsorted(ordered[:,1],gid):np.searchsorted(ordered[:,1],gid+1),0]
        expected=np.arange(first[idx],20001,period[idx],dtype=np.int32)
        out.append(dict(gid=gid,bias_pA=float(bias[idx]),init_mV=float(init[idx]),first_tick=first[idx],
                        period_ticks=period[idx],expected_n=len(expected),observed_n=len(actual),
                        matched=int(np.array_equal(actual,expected)),
                        mismatched_actual_ticks='' if np.array_equal(actual,expected) else ' '.join(map(str,actual))))
    return out, min(m1,m2)

def factorial(by_state):
    # Enumerate 3**4 - 2**4 nonempty conditional differences, all exact integers.
    for spec in itertools.product('01*',repeat=4):
        if '*' not in spec: continue
        keys=[b for b in BITS if all(a=='*' or a==s for a,s in zip(spec,b))]
        sign={b:(-1)**sum(a=='*' and s=='0' for a,s in zip(spec,b)) for b in keys}
        yield ''.join(spec),sign
    yield '1111-1100',{'1111':1,'1100':-1}
    yield '1100-0111',{'1100':1,'0111':-1}

def contact_bound(bg, runs):
    # Compare new runs with fixed A,B,D, varying C. MF→PC drive cancels.
    on,off=runs[bg,'1011'],runs[bg,'1001']
    assert np.array_equal(raster(on[0],['MF_L']),raster(off[0],['MF_L']))
    ex=np.array([entry[2][SL['PC_L'],0] for entry in (on,off)])
    inh=on[2][SL['PC_L'],1]
    assert np.array_equal(inh,off[2][SL['PC_L'],1])
    def source_counts(e,p,delay):
        # Ignore plastic first-spike suppression for IO to get a safe upper bound.
        t,g=raster(e,[p]).T
        return np.bincount(g[(t+delay>=10000)&(t+delay<20000)],minlength=2576)[SL[p]]
    io=[int(source_counts(x[0],'IO_L',40).max()) for x in (on,off)]
    c_diff=ex[0]-ex[1]
    gr=np.sort(source_counts(on[0],'Granule_L',20))
    c_lo=np.maximum(c_diff-io[0],gr[:6].sum())
    c_hi=np.minimum(c_diff+io[1],gr[-6:].sum())
    # D consists of five distinct Basket and five distinct Stellate sources per PC.
    b,s=(np.sort(source_counts(on[0],p,20)) for p in REL[1:])
    b_lo=np.maximum(inh-s[-5:].sum(),b[:5].sum())
    s_lo=np.maximum(inh-b[-5:].sum(),s[:5].sum())
    assert np.all(c_hi>=c_lo) and np.all(inh>=b_lo+s_lo)
    return dict(background=bg,on='1011',off='1001',EX_difference=int(c_diff.sum()),
                IO_max_events_on=io[0],IO_max_events_off=io[1],
                C_lower_contacts=int(c_lo.sum()),C_upper_contacts=int(c_hi.sum()),
                C_min_per_PC=int(c_lo.min()),C_positive_PC=int(np.sum(c_lo>0)),
                D_contacts=int(inh.sum()),D_min_per_PC=int(inh.min()),D_positive_PC=int(np.sum(inh>0)),
                basket_lower_contacts=int(b_lo.sum()),stellate_lower_contacts=int(s_lo.sum()))

def identify_c(runs):
    # Additional identifiability check using only the new archives. Each PC
    # receives one IO address and static C contacts of 0.5 nS, if C is on.
    # IO resource release is reconstructed from the complete archived spike train.
    possible=np.ones((360,112),dtype=bool)
    io={}; granule={}; results=[]
    for (bg,bits),ex in PC_EX.items():
        e=raster(runs[bg,bits][0],['IO_L'])
        observed=np.zeros((112,2))
        for i in range(112):
            train=e[e[:,1]==SL['IO_L'].start+i,0]
            x,u=0.,.5
            for prev,t in zip(train,train[1:]):
                x=1.+(x*(1.-u)-1.)*math.exp(-.1*(t-prev)/100.)
                u=.9
                if 10000<=t+40<20000:
                    observed[i]+=(1,30.*x*u)
        io[bg,bits]=observed
        if bits[0]=='0':
            cand=ex[:,None,0]-observed[None,:,0]
            pred=.5*cand+observed[None,:,1]
            valid=(cand>=0)&(np.abs(pred-ex[:,None,1])<=1e-10*np.maximum(1.,np.abs(ex[:,None,1])))
            if bits[2]=='0': valid &= cand==0
            possible &= valid
            # Unique contact COUNT per PC, not necessarily a unique IO source.
            counts=np.array([np.unique(c[m]).item() for c,m in zip(cand,valid)],dtype=int)
            if bits[2]=='1':
                ident=(bg,bits[1])
                assert np.array_equal(granule.setdefault(ident,counts),counts)
    assert np.array_equal(granule['rest','0'],granule['driven','0'])
    assert np.all(possible.any(axis=1))
    for bg in BGS:
        ref=None
        for (context,bits),ex in PC_EX.items():
            if context!=bg or bits[0]=='0': continue
            c=granule[bg,bits[1]] if bits[2]=='1' else np.zeros(360)
            a=ex[:,None,:]-io[bg,bits][None,:,:]-c[:,None,None]*np.array([1.,.5])
            if ref is None: ref=a
            possible &= (a[:,:,0]>=0)&(a[:,:,1]>=-1e-10)&(a[:,:,0]==ref[:,:,0])
            possible &= np.abs(a[:,:,1]-ref[:,:,1])<=1e-10*np.maximum(1.,np.abs(ex[:,None,1]))
        assert np.all(possible.any(axis=1))
    for bg in BGS:
        for i in range(360):
            results.append(dict(background=bg,PC_local_id=i,
                B0_C_contacts=int(granule[bg,'0'][i]),B1_C_contacts=int(granule[bg,'1'][i]),
                B0_D_contacts=int(runs[bg,'1011'][2][SL['PC_L'],1][i]),
                compatible_IO_sources=int(possible[i].sum())))
    return results


def main():
    raw('cycle_12/mf_protocol.md')
    runs={(bg,b):read(bg,b) for bg in BGS for b in BITS}
    common=['topology_sha256','manifest_scaffold_sha256','structure_seed','effective_cells_sha256','registered_pairs','engineered_pairs']
    receipts=[r for e,r,a in runs.values()]
    for key in common: assert len({r['graph'][key] for r in receipts})==1,key
    for key in ['native_cell_index_sha256','native_settings_sha256']:
        assert len({r['graph'][key] for r in receipts if 'command_clock' in r})==1,key
    assert len({r['graph']['effective_synapses_sha256'] for r in receipts})==16
    for b in BITS:
        assert runs['rest',b][1]['graph']['effective_synapses_sha256']==runs['driven',b][1]['graph']['effective_synapses_sha256']
    inputs=[]; checks=[]; negatives=[]; rates=[]; effects=[]; shared=[];bounds=[]
    fixed=raster(runs['rest','0000'][0],REL)
    granules,margin=verify_constant(runs['rest','0000'][0])
    table('granule_closed_form',granules)
    assert all(row['matched'] for row in granules)
    for bg in BGS:
        ext={runs[bg,b][1]['external_input_sha256'] for b in BITS}
        expanded={runs[bg,b][1]['command_clock']['expanded_sha256'] for b in BITS if b not in OLD}
        assert len(ext)==len(expanded)==1
        if bg=='rest':
            assert sha256(bytes(29*8*4000)).hexdigest() in ext
            assert sha256(bytes(29*8*20000)).hexdigest() in expanded
        by_state={}
        for bits in BITS:
            e,r,a=runs[bg,bits]
            assert not raster(e,['Golgi_L']).size
            rel=raster(e,REL)
            refkey='0'+bits[1]+'00'
            assert np.array_equal(rel,raster(runs[bg,refkey][0],REL))
            if bits[1]=='0': assert np.array_equal(rel,fixed)
            fixed_inputs=['MF_L','Golgi_L','Ia','Skin']
            sensory=raster(e,fixed_inputs)
            assert np.array_equal(sensory,raster(runs[bg,'0000'][0],fixed_inputs))
            inputs.append(dict(background=bg,ABCD=bits,origin='old' if bits in OLD else 'new',
                        events=len(e),event_sha256=hash_array(e),relay_sha256=hash_array(rel),
                        mf_golgi_ia_skin_sha256=hash_array(sensory),
                        synapse_sha256=r['graph']['effective_synapses_sha256'],
                        external_sha256=r['external_input_sha256'],
                        expanded_sha256=r.get('command_clock',{}).get('expanded_sha256','')))
            for lo,hi in [(0,10000),(10000,20000),(0,20000)]:
                ct,cv,cv2=rate_metrics(e,lo,hi)
                if lo==10000: by_state[bits]=(ct,cv,cv2)
                for p,s in SL.items():
                    count=ct[s]; eligible=count>=3
                    rates.append(dict(background=bg,ABCD=bits,window_ms=f'({lo//10},{hi//10}]',population=p,
                              n=len(count),active=int((count>0).sum()),silent=int((count==0).sum()),
                              one_two=int(((count>0)&(count<3)).sum()),at_least3=int(eligible.sum()),
                              at_least11=int((count>=11).sum()),at_least31=int((count>=31).sum()),
                              spikes=int(count.sum()),Hz=float(count.sum()*10000/((hi-lo)*len(count))),
                              mean_CV=mean(cv[s][eligible]),mean_CV2=mean(cv2[s][eligible])))
        for old,new in [('1100','1000'),('0100','0000')]:
            source,target=runs[bg,old][0],runs[bg,new][0]
            for p in list(POPS)+['nonrelay_combined']:
                keep=[p] if p!='nonrelay_combined' else [g for g in POPS if g not in REL]
                x,y=raster(source,keep),raster(target,keep)
                same=np.array_equal(x,y)
                checks.append(dict(background=bg,old=old,new=new,population=p,n_old=len(x),n_new=len(y),
                                   identical=int(same),old_sha256=hash_array(x),new_sha256=hash_array(y)))
                if p not in REL: assert same,(bg,old,new,p)
                if p=='nonrelay_combined':
                    negatives.append(dict(background=bg,old=old,new=new,event_count=len(x),identical=bool(same)))
        bounds.append(contact_bound(bg,runs))
        for pop,sl in SL.items():
            for label,sign in factorial(by_state):
                delta=sum(s*by_state[b][0][sl] for b,s in sign.items())
                effects.append(dict(background=bg,population=pop,contrast=label,spike_diff=int(delta.sum()),n=len(delta),
                          Hz=float(delta.mean()),n_positive=int((delta>0).sum()),n_zero=int((delta==0).sum()),
                          n_negative=int((delta<0).sum()),archive_coefficient=sum(s for b,s in sign.items() if b in OLD)))
            if pop in ('PC_L','Lat_E_L'):
                for threshold in [3,11,31]:
                    gids=np.flatnonzero(np.logical_and.reduce([v[0][sl]>=threshold for v in by_state.values()]))+sl.start
                    for b,(ct,cv,cv2) in by_state.items():
                        shared.append(dict(background=bg,population=pop,ABCD=b,min_spikes=threshold,
                             n_shared=len(gids),GID_sha256=hash_array(gids.astype('<i4')),
                             Hz=mean(ct[gids]),mean_CV=mean(cv[gids]),mean_CV2=mean(cv2[gids])))
    table('archive_checks',inputs)
    table('negative_controls',checks)
    table('population_windows',rates)
    table('conditional_effects_second_s',effects)
    table('primary_common_second_s',shared)
    table('contact_bounds',bounds)
    table('pc_contact_identity',identify_c(runs))
    summary=dict(commit=REV,files=FILES,protocol=FOLDER+'cycle_12/mf_protocol.md',
                 groups={p:[s.start,s.stop] for p,s in SL.items()},
                 graph_shared={k:receipts[0]['graph'][k] for k in common},native_new_only={
                     k:next(r['graph'][k] for r in receipts if 'command_clock' in r)
                     for k in ['native_cell_index_sha256','native_settings_sha256']},
                 n_archives=len(runs),total_events=sum(len(x[0]) for x in runs.values()),old_negative_controls=negatives,
                 negative_nonrelay_group_pairs=4*(len(POPS)-3),granule_gids_verified=len(granules),
                 min_fractional_threshold_distance_ticks=margin,
                 B0_granule_spikes_per_full_run=sum(q['observed_n'] for q in granules),
                 B0_relay_spikes_per_full_run=len(fixed),B0_relay_sha256=hash_array(fixed),
                 B0_exact_trajectories=16,external_invariant=True,relay_invariant=True,
                 no_animal_data=True,biological_validation=False)
    save('checks.json',json.dumps(summary,indent=2,sort_keys=True,allow_nan=False)+'\n')
    print(negatives,bounds,summary['total_events'],summary['B0_granule_spikes_per_full_run'])
    for row in effects:
        if row['population'] in ('PC_L','Lat_E_L') and row['contrast'] in ('*111','1*11','11*1','111*','1111-1100','**11','11**','10**','1100-0111'):
            print(*row.values())

if __name__=='__main__':
    main()
