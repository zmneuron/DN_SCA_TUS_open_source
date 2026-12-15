import json, csv, hashlib, math, pathlib, itertools
import numpy as np
from pathlib import Path as P
S=P('src')
N=S/'nominal_target'
R=N/'record'
M=S/'nominal_replay'
T=S/'task'
B=S/'results/batch'
read=lambda p:json.loads(p.read_text())
def dump(p,d):
    P(p).write_text(json.dumps(d,ensure_ascii=False,indent=2,default=lambda n:n.item())+'\n')
def rows(p):
    with P(p).open() as f: return list(csv.DictReader(f))
def write(p,v):
    with P(p).open('w') as f:
        w=csv.DictWriter(f,list(v[0])); w.writeheader();w.writerows(v)
def close(a,b):
    return np.allclose(a,b,atol=1e-9,rtol=1e-7)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for c in iter(lambda:f.read(1024*1024),b''): h.update(c)
    return h.hexdigest()
def full(g,s,a):return T/g/f'x64_s{s}_MP_{a:+g}mm_49s'
def br(g,s,a,name):return R/f'{g}_{s}'/f'{name}_{a:+g}'
def load(p,key='values'):
    with np.load(p) as z:return z[key]
grids=['base','fine']
seeds=[18041,18042]
amps=[0.,-1.5,1.5]
arms=['native','nominal']
prod=itertools.product
task=read(S/'data/task_protocol.json')
cfg=read(S/'native_config.json')
inp=S/'parent_source/parent_source/inherited/inputs'
params=read(inp/'model/body_parameters.json')['values']
app=read(inp/'physiology_v2/adoption_round/rotating_rungs/data/apparatus.json')['observed']
p=app['pitch_mm']; n=app['rungs'];rad=n*p/math.tau
cen=-500*params['fore_hind_spacing_m']
def axis(enc,k):
    theta=(enc+k*p-cen)/rad
    return cen+rad*np.sin(theta),rad*(np.cos(theta)-np.cos(cen/rad))
def geometry(a):
    # Recompute all candidate rung centers row-wise, including full revolutions.
    enc,x,z,force=a[:,1],a[:,3],a[:,4],a[:,5]
    mid=np.floor(-enc/p).astype(int)
    ids=mid[:,None]+np.arange(-n//2,n//2)
    xx,zz=axis(enc[:,None],ids)
    dist2=np.clip(np.abs(xx-x[:,None])-1000*params['pad_half_flat_m'],0,None)**2+(zz-z[:,None])**2
    j=dist2.argmin(axis=1); ix=np.arange(len(j));id0=ids[ix,j]
    loaded=(z>=zz[ix,j])&(force>=params['load_threshold_N'])
    assert np.array_equal(id0,a[:,7]) and np.array_equal(loaded,a[:,8])
    return id0,loaded
def events(a,force_only=False):
    # Intervals of continuous unloading and continuous load on a single rod.
    state=np.where(a[:,5]>=params['load_threshold_N'] if force_only else a[:,8]>0,a[:,7],-9999)
    points=np.r_[0,np.where(state[1:]!=state[:-1])[0]+1,len(a)]
    off=None
    for i,j in zip(points[:-1],points[1:]):
        span=a[j-1,0]-a[i,0]
        if state[i]==-9999:
            if span>=8:off=i
        elif off is not None and span>=2:
            k=i+np.searchsorted(a[i:j,0]-a[i,0],2)
            yield int(i),int(k),int(state[i])
            off=None
def endpoint(a):
    e=events(a)
    i0,j0,r0=next(e);i1,j1,r1=next(e)
    target=r0+2
    err=a[j1,3]-axis(a[j1,1],target)[0]
    return [i0,j0,r0,i1,j1,r1,target,err]
def graph(g,s):
    f=full(g,s,0);return f.parent/read(f/'run.json')['graph']
def pool_mapping(g,s):
    cs=rows(graph(g,s)/'cells.csv')
    ids=np.full(len(cs),-1,np.int16)
    for c in cs:
        if c['population']=='MN':
            ids[int(c['gid'])]=['LF','RF','LH','RH'].index(c['limb'])*4+['protract','retract','flex','extend'].index(c['muscle'])
    assert np.all(np.bincount(ids[ids>=0])==8)
    return ids
