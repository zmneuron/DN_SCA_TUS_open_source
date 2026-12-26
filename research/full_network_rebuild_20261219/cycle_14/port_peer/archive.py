"""Single UD archival file. Recompute the scalar port vector and compare archived estimates."""
from pathlib import Path
from hashlib import sha256
import math
import gzip
import json
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from numerics import ROOT, MANIFEST, TOL, emit, ports, sp, ep, neural

LATE = ROOT/'research/full_network_rebuild_20261219/cycle_10/late_01'
STATE = 'UD'
W = ('euler_1000/UD.npz','euler_1000/exchange.json.gz')
INDEX = json.loads((LATE/'sha256.json').read_text())
for path in W:
    read=(LATE/path).read_bytes()
    digest=sha256(read).hexdigest()
    assert INDEX[path]==dict(bytes=len(read),sha256=digest)
    emit('archive_digest',path=path,sha256=digest,bytes=len(read))

exchange=json.loads(gzip.decompress((LATE/W[1]).read_bytes()))
r=exchange['state_receipts'][STATE]
m=r['port_observation']
ss=m['source_split']
a,b=ss['start_tick'],ss['stop_tick']
h=r['dt_ms']
assert (a,b,h,r['seed'],r['mode'],r['tus_route'])==(20000,50000,.1,202612271,'MP','sham')
assert r['terminal_window_ms']==[a*h,b*h]==[m['start_ms'],m['stop_ms']]==exchange['analysis_window_ms']
assert not r['animal_count'] and not r['biological_validation']
assert r['overrides']['profile_name']==STATE and r['numerics']['membrane_solver']=='euler'
assert tuple(m['raw_columns'])==ports.COLUMNS and tuple(m['ports'])==ports.COMPONENTS
assert tuple(ss['delivered_sources'])==sp.SOURCES and tuple(ss['arrival_ports'])==sp.RAW_PORTS
assert tuple(ss['arrival_sources'])==sp.SOURCES[:2] and ss['native_window_verified']
n=MANIFEST.total_cells
assert n==2576 and tuple(MANIFEST.population_counts)==neural.POPULATIONS
with np.load(LATE/W[0],allow_pickle=False) as z:
    assert set(z.files)=={'stats','arrivals','delivered','events'}
    x,y,z0,events=(z[k] for k in ('stats','delivered','arrivals','events'))
for d,shape,dtype,digest in ((x,(n,3,7),'<f8',m['stats_sha256']),
                              (y,(3,n,3,7),'<f8',ss['delivered_sha256']),
                              (z0,(2,n,4,2),'<f8',ss['arrivals_sha256']),
                              (events,(r['n_spikes'],2),'<i4',r['spike_sha256'])):
    assert d.shape==shape and d.dtype==np.dtype(dtype) and np.isfinite(d).all() and d.min()>=0
    assert sha256(d.tobytes()).hexdigest()==digest
groups={'total':np.arange(n)}
offset=0
for p in MANIFEST.populations:
    groups[p.name]=np.arange(offset,offset+p.count)
    offset+=p.count
assert offset==n
assert np.array_equal(groups['Lat_E_L'],np.arange(1582,1807))
mem=np.ones(n,dtype=bool)
mem[groups['Ia']]=False
mem[groups['Skin']]=False
slow=np.isin(groups['total'],groups['Lat_E_L'])
vl=np.isin(groups['total'],groups['VL_R'])
span=(b-a)*h
assert np.array_equal(y[0],x) and not y[1:].any() and not z0[1].any()
assert not np.any(z0[...,0]%1) and np.array_equal(z0[...,0]>0,z0[...,1]>0)
assert np.all(x[:,:,0]>=y[:,:,:,0].max(axis=0)) and np.all(x[:,:,0]<=y[:,:,:,0].sum(axis=0))
assert np.array_equal(x[:,:,3],y[:,:,:,3].max(axis=0))
assert int(x[:,:,0].sum())==ss['aggregated_bins']==ss['graph_bins']
assert int(z0[0,:,:,0].sum())==ss['graph_positive_contacts']
np.testing.assert_allclose(x[:,:,1:3],y[:,:,:,1:3].sum(axis=0),rtol=TOL,atol=0.)
for i in (0,1):
    contacts=z0[i,:,:3].copy()
    contacts[:,0]+=z0[i,:,3]
    np.testing.assert_allclose(contacts[:,:,1],y[i,:,:,1],rtol=TOL,atol=0.)
    assert np.all(contacts[:,:,0]>=y[i,:,:,0])
    assert np.array_equal(contacts[:,:,0]>0,y[i,:,:,0]>0)
    for j,s in enumerate([mem,mem,slow,vl]):
        assert not z0[i,~s,j].any()

# Independent integer arithmetic with attainable extrema for positive integer gaps.
# These are necessary checks on moment data, not a recovery of the original train.
quality={'max_square_sum':0,'max_variance_product':0,'positive_area_without_bins':0}
def score(row,rev,merged):
    c,peak,area,last,s,q,mx=row
    assert all(v.is_integer() for v in (c,last,s,q))
    c,last,s,q=map(int,(c,last,s,q))
    assert 0<=c<=b-a and (peak>0)==(c>0)==(mx>0)
    if c:
        assert a<=last-s<=last<b and mx<=peak*(1+TOL) and peak<=c*mx*(1+TOL)
    else:
        assert not (last or s or q)
        if area>0 and merged: quality['positive_area_without_bins']+=1
    g=c-1
    if g>0:
        lo,r0=divmod(s,g)
        assert s>=g and (q-s)%2==0
        assert (g-r0)*lo**2+r0*(lo+1)**2 <= q <= (s-g+1)**2+g-1
        quality['max_square_sum']=max(quality['max_square_sum'],q)
        quality['max_variance_product']=max(quality['max_variance_product'],g*q,s*s)
    else:
        assert s==q==0
    nan=float('nan')
    return (c,peak,area,c*1000/span,peak/c if c else nan,s*h/g if g>0 else nan,
            math.sqrt((g*q-s*s)*g/(g-1))/s if g>=2 else nan,area*((-60-rev)/1000))

expected={}
for ix,(prefix,array) in enumerate([('',x),('graph_',y[0]),('injected_',y[1]),('surrogate_',y[2])]):
    for j,(component,rev) in enumerate([('ex',0),('in',-80),('slow',0)]):
        if ix==3 and j!=0:
            assert not array[:,j].any()
            continue
        mask=vl if ix==3 else slow if j==2 else mem
        assert not array[~mask,j].any()
        rows=np.full((n,8),np.nan)
        for gid in np.flatnonzero(mask):
            rows[gid]=score(array[gid,j],rev,ix==0)
        names=('positive_bins','sum_peaks_nS','area_nS_ms','positive_bin_rate_hz',
               'mean_peak_per_positive_bin_nS','interval_mean_ms','interval_cv','clamp_proxy_pC')
        for k,name in enumerate(names if ix==0 else names[:-1]):
            expected[prefix+component+'_'+name]=rows[:,k]
for i,source,what in ((0,'graph','contacts'),(1,'injected','calls')):
    for j,(component,mask) in enumerate(zip(('ex','in','slow','latin'),(mem,mem,slow,vl))):
        expected[f'{source}_{component}_{what}']=np.where(mask,z0[i,:,j,0],np.nan)
observed=ports.port_endpoints(x,groups,h,span)
observed.update(sp.source_endpoints({'delivered':y,'arrivals':z0},groups,h,span))
assert set(observed)==set(expected)==set(ports.PORT_METRICS+sp.SOURCE_METRICS)
populations=exchange['population_readouts'][STATE]
count=0
max_abs=0.
for key,values in expected.items():
    arr=observed[key]
    assert np.array_equal(np.isfinite(arr),np.isfinite(values))
    np.testing.assert_allclose(arr,values,rtol=TOL,atol=0,equal_nan=True)
    for pop,ids in groups.items():
        q=values[ids]
        q=q[np.isfinite(q)]
        mean=math.fsum(q)/len(q) if len(q) else None
        tab=exchange['decompositions'][pop][key]['all']
        items=[(tab['n'][STATE],tab['readouts'][STATE])]
        if pop!='total':
            items.append((populations[pop]['n_'+key],populations[pop][key]))
        for den,result in items:
            assert den==len(q) and ((mean is None)==(result is None)),(key,pop,den,len(q))
            if mean is not None:
                assert math.isclose(mean,result,rel_tol=TOL,abs_tol=0.),(key,pop,mean,result)
                max_abs=max(max_abs,abs(result-mean))
        count+=1
den={k:int(np.isfinite(expected[k]).sum()) for k in
     ('ex_positive_bins','ex_mean_peak_per_positive_bin_nS','ex_interval_mean_ms','ex_interval_cv',
      'in_interval_cv','slow_positive_bins','slow_interval_cv','graph_ex_contacts','graph_latin_contacts',
      'injected_ex_positive_bins','injected_ex_interval_cv','surrogate_ex_positive_bins')}
emit('single_ud_archive',metrics=len(observed),cell_metric_positions=len(observed)*n,population_checks=count,
     support=den,max_abs_mean_error=max_abs,quality=quality,clock=[a,b],max_exact_binary64_integer=2**53,
     graph_contacts=int(z0[0,:,:,0].sum()),positive_bins=int(x[:,:,0].sum()),
     all_fields_pass=True,animal_count=0,biological_validation=False)
