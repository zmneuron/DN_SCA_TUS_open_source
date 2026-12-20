"""Offline event reconstruction, independent of the C queue and binned alpha recurrence.

Uses only ordered spikes, the static graph and imposed synthetic inputs.
All arrivals from the same receptor in one tick are combined before counting.
"""
from __future__ import annotations

import math

import numpy as np


def release(ticks, p, dt):
    """Postsynaptic peak emitted per presynaptic spike, using post-release depletion."""
    if p["tau_rec_ms"]==0:
        return np.full(len(ticks),p["peak_nS"])
    previous=None
    emitted=[]
    for at in ticks:
        if previous is None:
            available=p["initial_x"]
            probability=p["initial_u"]
        else:
            interval=(at-previous)*dt
            tau=p["tau_fac_ms"]
            available=1-depletion*math.exp(-interval/p["tau_rec_ms"])
            residual=probability*math.exp(-interval/tau) if tau else 0.
            probability=residual+p["U"]*(1-residual)
        scale=available*probability
        emitted.append(p["peak_nS"]*scale)
        depletion=1-available+scale
        previous=at
    return np.asarray(emitted)


def native_arrivals(net, events, stop, only=None):
    """Expand one emitted impulse per source and path into individual soma contacts."""
    trains=[[] for _ in net.cells]
    for tick,gid in events.tolist():
        trains[gid].append(tick)
    trains=[np.asarray(train,dtype=np.int64) for train in trains]
    for path in net.pathways:
        if path["peak_nS"]==0 or (only and path["name"] not in only):
            continue
        pid=path["path_id"]
        contacts=net.edges[net.edges[:,2]==pid,:2]
        changes=np.r_[0,np.flatnonzero(np.diff(contacts[:,0]))+1,len(contacts)]
        lag=round(path["delay_ms"]/net.dt_ms)
        post=[]; when=[]; weight=[]
        for a,b in zip(changes[:-1],changes[1:]):
            pre=contacts[a,0]
            targets=contacts[a:b,1]
            spikes=trains[pre]
            spikes=spikes[spikes+lag<stop]
            if not len(spikes):
                continue
            peaks=release(spikes,path,net.dt_ms)
            ok=peaks>0.
            if not ok.any():
                continue
            post.append(np.tile(targets,int(ok.sum())))
            when.append(np.repeat(spikes[ok]+lag,len(targets)))
            weight.append(np.repeat(peaks[ok],len(targets)))
        if post:
            port={"EX":0,"LATIN":0,"IN":1,"SLOW":2}[path["receptor"]]
            yield path["name"],port,np.concatenate(post).astype(np.int64),np.concatenate(when),np.concatenate(weight)


def port_stats(net,events,stop,*,start=0,extra=None,only=None):
    """Sum a sampled analytical alpha kernel for each emitted impulse and bin peaks."""
    if net.mode!="MP":
        raise ValueError("native-arrival check applies to MP only")
    n=len(net.cells)
    dt=net.dt_ms
    output=np.zeros((n,3,7))
    components=[[],[],[]]
    if extra is not None:
        gids,pulses=extra
        pulse=[(at,w) for at,w in pulses.items() if at<stop and w>0]
        if pulse:
            ts,weights=map(np.asarray,zip(*pulse))
            components[0].append((np.tile(gids,len(ts)),np.repeat(ts,len(gids)),np.repeat(weights,len(gids))))
    report={}
    for name,ch,posts,times,peaks in native_arrivals(net,events,stop,only):
        report[name]=dict(positive_edge_arrivals=len(times),sum_peaks_nS=float(peaks.sum()))
        components[ch].append((posts,times,peaks))
    for channel,items in enumerate(components):
        if not items:
            continue
        ids,ticks,weights=map(np.concatenate,zip(*items))
        # Analytic single-impulse response, summed over the original sample grid.
        # Earlier arrivals contribute area during [start, stop), but no new bin.
        taus=net._fp[ids,7+channel]
        for tau in np.unique(taus):
            select=taus==tau
            lag=np.arange(0,stop+1,dtype=float)*dt/tau
            area=np.cumsum(lag*np.exp(1-lag)*dt)
            pos=ticks[select]
            contribution=(area[stop-pos]-area[np.maximum(start-pos,0)])*weights[select]
            output[:,channel,2]+=np.bincount(ids[select],weights=contribution,minlength=n)
        valid=ticks>=start
        key=ids[valid]*stop+ticks[valid]
        if not len(key):
            continue
        order=np.argsort(key,kind="stable")
        key=key[order]
        first=np.r_[0,np.flatnonzero(np.diff(key))+1]
        magnitude=np.add.reduceat(weights[valid][order],first)
        gid,tick=np.divmod(key[first],stop)
        same=np.diff(gid)==0
        gaps=np.diff(tick)[same].astype(float)
        output[:,channel,0]=np.bincount(gid,minlength=n)
        output[:,channel,1]=np.bincount(gid,weights=magnitude,minlength=n)
        np.maximum.at(output[:,channel,3],gid,tick)
        output[:,channel,4]=np.bincount(gid[1:][same],weights=gaps,minlength=n)
        output[:,channel,5]=np.bincount(gid[1:][same],weights=gaps**2,minlength=n)
        np.maximum.at(output[:,channel,6],gid,magnitude)
    return output,report
