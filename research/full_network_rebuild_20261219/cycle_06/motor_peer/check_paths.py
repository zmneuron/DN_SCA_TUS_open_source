"""Reconstruct archived shortest paths using raw native CSR buffers and a heap.
Also test first mismatches against the first actually mismatching incoming parent per GID.
"""
from pathlib import Path
from collections import defaultdict
from hashlib import sha256
from heapq import heappop,heappush
import csv,json
import numpy as np
from dn_sca_tus.full_network import FullNetworkRunner,build_default_manifest
a=Path("research/full_network_rebuild_20261219/cycle_06/motor_paths_01")
s=Path("peer")
orig=json.loads((a/"receipt.json").read_text())
def audit_sources(root):
    return [p for p,h in orig['source_sha256'].items() if not (root/p).exists() or sha256((root/p).read_bytes()).hexdigest()!=h]
index=json.loads((a/"sha256.json").read_text())
results=dict(source_changed_current=audit_sources(Path(".")),source_changed_parent=audit_sources(s/"parent_snapshot"),index_files=len(index),index_failures=[k for k,v in index.items() if (a/k).stat().st_size!=v['bytes'] or sha256((a/k).read_bytes()).hexdigest()!=v['sha256']])
m=build_default_manifest()
net=FullNetworkRunner(m,seed=5)._backend({})
groups=defaultdict(set)
for c in net.cells:
    p,l,u,g=c['population'],c['limb'],c['muscle'],c['gid']
    groups[p].add(g)
    if p in ('Ia','Skin','MN','SpIN'):
        groups[p+'_'+l].add(g)
        if p in ('MN','SpIN'): groups[p+'_'+l+'_'+u].add(g)
def edges(cut,exc_only):
    linked=[[] for x in net.cells]
    for start in range(len(linked)):
        for dest,path,delay,port in net._edge4[net._offset[start]:net._offset[start+1]]:
            if (not exc_only or port!=1) and net._paths[path,0]>0 and net.pathways[path]['name']!=cut:
                linked[start].append((int(dest),int(delay)+1))
    return linked
def times(adj,starts):
    dist=[float('inf')]*len(adj)
    q=[]
    for gid,v in starts.items():
        dist[gid]=v
        heappush(q,(v,gid))
    while q:
        t,u=heappop(q)
        if t>dist[u]:continue
        for j,dt in adj[u]:
            alt=t+dt
            if alt<dist[j]:
                dist[j]=alt
                heappush(q,(alt,j))
    return np.array(dist)
def minmax(x,f):
    return str(int(f(x))) if x else ''
with (a/"sparse_paths.csv").open() as f: sr=list(csv.DictReader(f))
with (a/"observations.csv").open() as f: ob=list(csv.DictReader(f))
sp_errors=[]; obs_errors=[]; extra_errors=[]
reports=[]
bounds=np.load(a/'earliest_ticks_by_gid.npz')
for cut in ('intact','Lat_to_VL','CFA_L5_to_SpIN'):
    for mode in ('excitatory_only','nonzero_all_receptors'):
        adj=edges(cut,mode=='excitatory_only')
        cache={}
        for row in sr:
            if row['graph']!=cut or row['mode']!=mode:continue
            source,target=row['source'],row['target']
            if source not in cache:
                cache[source]=times(adj,{x:0 for x in groups[source]})
            d=cache[source][list(groups[target])]
            valid=d[np.isfinite(d)].tolist()
            values=[str(len(groups[source])),str(len(d)),str(len(valid)),minmax(valid,min),minmax(valid,max)]
            if values!=list(row.values())[4:]:sp_errors.append([row,values])
    dist=cache['Lat_E_L']
    if not np.array_equal(dist,bounds[cut]):extra_errors.append(cut+'.earliest_ticks')
    for seed in (5,20261219,20261220):
        label=f"{cut}_{seed}"
        def read(bias):
            src=a/f"{label}_{bias}.npz"
            ev=np.load(src)['events']
            rec=json.loads(src.with_suffix('.json').read_text())
            if sha256(ev.astype('<i4').tobytes()).hexdigest()!=rec['spike_sha256']:extra_errors.append(label+'_digest')
            keys=ev[:,0].astype(np.int64)*2576+ev[:,1]
            if not (np.diff(keys)>0).all(): extra_errors.append(label+'_unordered')
            tests=list(map(tuple,ev.tolist()))
            if len(set(tests))!=len(tests):extra_errors.append(label+'_not_unique')
            return ev,set(tests)
        x,sx=read(185);y,sy=read(250)
        delta=sx.symmetric_difference(sy)
        first=np.full(2576,np.inf)
        for t,g in delta:first[g]=min(first[g],t)
        time_sources={g:first[g] for g in groups['Lat_E_L'] if np.isfinite(first[g])}
        lower=times(adj,time_sources)
        upstream=np.full(2576,np.inf)
        for g in np.where(np.isfinite(first))[0]:
            for j,cost in adj[g]:
                upstream[j]=min(upstream[j],first[g]+cost)
        cross=np.array(sorted(set(range(2576))-groups['Lat_E_L']))
        impossible=cross[first[cross]<upstream[cross]]
        source=min(time_sources.values())
        summary={"case":label,"first_Lat":int(source),"source_specific_violations":int(np.sum(first<lower)),"parent_violations":impossible.tolist()}
        for row in ob:
            if row['graph']!=cut or int(row['seed'])!=seed:continue
            name=row['group']
            ids=groups[name]
            ix=x[np.isin(x[:,1],list(ids))]
            iy=y[np.isin(y[:,1],list(ids))]
            t=[tick for tick,gid in delta if gid in ids]
            expected=[str(len(ids)),str(int(np.isfinite(dist[list(ids)]).sum())),str(len(ix)),str(len(iy)),str(len(t)),minmax(t,min),str(np.array_equal(ix,iy))]
            if expected!=list(row.values())[3:]:obs_errors.append([row,expected])
            if name=='MN':
                summary['unmatched_MN']=len(t)
                summary['first_MN']=min(t) if t else None
                summary['first_MN_anchor']=int(source+np.min(dist[list(ids)])) if t else None
                summary['first_MN_source_specific']=int(min(lower[list(ids)])) if t else None
                summary['first_MN_parent']=int(min(upstream[list(ids)])) if t else None
        reports.append(summary)
results.update(sparse_rows=len(sr),observation_rows=len(ob),sparse_errors=sp_errors,observation_errors=obs_errors,extra_errors=extra_errors,paired=reports)
net.close()
(s/'path_validation.json').write_text(json.dumps(results,indent=2))
print(json.dumps(results,indent=2))
