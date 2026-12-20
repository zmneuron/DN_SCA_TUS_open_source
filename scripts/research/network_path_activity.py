"""Source-side reconstruction of graph contact, peak and alpha histories.

Does not instantiate a simulator or use the observer code. One emitted packet
may be delivered to many targets. A positive contact is not a thresholded event.
"""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
import json
import math

import numpy as np

from scripts.research.network_artifacts import SOURCE
from scripts.research.network_spike_support import require, validate_events

N = 2576
SORTED_PORTS = ("EX","IN","SLOW","LATIN")
TAU_COLUMN = (8,9,10,8)
NO_SOURCE = "no_source_spikes"
NO_ADDRESS = "no_connected_source_spikes"
ZERO_WEIGHT = "zero_effective_weight"
ZERO_RELEASE = "all_releases_zero"
IN_FLIGHT = "all_pending"
PAST_ONLY = "past_only"
TRANSMITTED = "consumed"


def release_train(times, row, dt):
    """Resource deficit just after the preceding release, separately for each train."""
    w = row["peak_nS"]
    rec,fac = row["tau_rec_ms"],row["tau_fac_ms"]
    if w==0. or rec==0.:
        return np.full(len(times),w,dtype=float)
    u = row["initial_u"]
    x = row["initial_x"]
    peak = []
    for i,j in enumerate(times):
        if i:
            gap = (j-previous)*dt
            # Fraction available = unreleased fraction + recovered deficit.
            x = remaining+(1.-remaining)*(-math.expm1(-gap/rec))
            u = row["U"]+((1-row["U"])*u*math.exp(-gap/fac) if fac else 0.)
        peak.append(w*x*u)
        remaining = x*(1-u)
        previous = j
    return np.asarray(peak)


def path_status(w,src,eligible,positive,past,current):
    if w==0.:
        return ZERO_WEIGHT
    if not src:
        return NO_SOURCE
    if not eligible:
        return NO_ADDRESS
    if not positive:
        return ZERO_RELEASE
    if not past and not current:
        return IN_FLIGHT
    return TRANSMITTED if current else PAST_ONLY


@lru_cache(maxsize=24)
def kernel_tail(stop,dt,tau):
    # Discrete nonnegative suffix. A difference of two prefixes would lose late tails.
    z = np.arange(1,stop+1,dtype=float)*dt/tau
    suffix = np.r_[np.cumsum((dt*z*np.exp(1-z))[::-1])[::-1],0.]
    suffix.setflags(write=False)
    return suffix


def checked_paths(paths,r):
    parameters = r["overrides"]["pathways"]
    require(set(parameters) <= {p["name"] for p in paths},"unregistered projection override")
    rows = [dict(p,peak_nS=parameters.get(p["name"],p["peak_nS"])) for p in paths]
    active = np.array([[p[k] for k in ("peak_nS","U","tau_rec_ms","tau_fac_ms","initial_x")]
                       for p in rows],dtype="<f8")
    require(sha256(active.tobytes()).hexdigest()==r["graph"]["effective_synapses_sha256"],
            "effective release rows do not match archive")
    require(all(p["peak_nS"]>=0 and (p["peak_nS"]==0 or q["peak_nS"]>0)
                for p,q in zip(rows,paths)),"invalid path activation")
    require(all(pop=="Lat_E_L" and set(fields)=={"bias_pA"}
                for pop,fields in r["overrides"]["intrinsic"].items()), "unreviewed membrane override")
    return rows


def verify_events(r, events, graph, groups):
    h,d = r["dt_ms"],r["duration_ms"]
    stop = round(d/h)
    require(r["mode"]=="MP" and r["animal_count"]==0 and not r["biological_validation"] and
            r["behavior"]["incomplete"] and r["behavior"]["valid_steps"]==0 and
            r["graph"]["topology_sha256"]==graph and r["graph"]["verified"] and
            r["graph"]["structure_seed"]==20261219 and r["dynamic_backend_edges"]==70876 and
            r["registered_backend_edges"]==46540 and r["dynamic_backend_cells"]==2576 and
            r["dynamic_backend_pathways"]==50 and r["disease_profile"] in ("healthy","SCA_unspecified") and
            d==stop*h and h in (.1,.05,.025),"trajectory contract")
    validate_events(events,N,stop,r["spike_sha256"])
    n = np.bincount(events[:,1],minlength=N)
    require(len(events)==r["n_spikes"] and r["population_spike_counts"]==
            {k:int(n[g].sum()) for k,g in groups.items() if k!="total"},"event population totals")
    return stop


def prepare(events,groups,edges,paths,r,params):
    """Reusable packet histories, including zero-gain, unconnected and future arrivals."""
    h = r["dt_ms"]
    ts,gids = events.T
    order = np.argsort(gids,kind="stable")
    times = ts[order].astype(np.int64)
    index = np.r_[0,np.cumsum(np.bincount(gids,minlength=N))]
    for p in checked_paths(paths,r):
        pid = p["path_id"]
        src,dst = p["source"],p["target"]
        port = SORTED_PORTS.index(p["receptor"])
        tau = params["populations"][dst][TAU_COLUMN[port]]
        lag = round(p["delay_ms"]/h)
        links = edges[edges[:,2]==pid]
        require(len(links)==p["n_edges"] and np.all(links[:,4]==port) and
                np.all(links[:,3]*.1==p["delay_ms"]) and h*lag==p["delay_ms"],
                "address or delay drift")
        pre,post = links[:,:2].T
        degree = np.bincount(pre,minlength=N)
        origin = groups[src]
        # GIDs are contiguous within every registered population.
        a,b = index[origin[0]],index[origin[-1]+1]
        t = times[a:b]
        g = gids[order[a:b]]
        peaks = np.empty(len(t))
        if not p["tau_rec_ms"] or not p["peak_nS"]:
            peaks.fill(p["peak_nS"])
        else:
            for i in origin:
                lo,hi = index[i]-a,index[i+1]-a
                if hi>lo:
                    peaks[lo:hi] = release_train(t[lo:hi].tolist(),p,h)
        require(np.isfinite(peaks).all() and np.all(peaks>=0.),"invalid release")
        yield p,pre,post,degree,t,g,peaks,t+lag,port,tau


def coverage(hist,h,start,stop,targets):
    """Account for every contact opportunity from t=0 through stop inclusive."""
    p,pre,post,degree,t,g,peaks,at,port,tau = hist
    take = t<=stop
    degree_event = degree[g]
    eligible = take & (degree_event>0)
    positive = eligible & (peaks>0)
    past = positive & (at<start)
    now = positive & (at>=start) & (at<stop)
    def total(mask):
        return int(degree_event[mask].sum())
    def by_gid(mask,amount=None):
        return np.bincount(g[mask],weights=amount,minlength=len(degree))
    contact = by_gid(now)
    strength = by_gid(now,peaks[now])
    positive_count = total(positive)
    possible = total(eligible)
    before,current = total(past),total(now)
    pending = total(positive & (at>=stop))
    off = possible if not p["peak_nS"] else 0
    suppressed = possible-off-positive_count
    require(off+suppressed+before+current+pending==possible, "unbalanced release")
    if suppressed:
        require(p["initial_x"]==0 and p["initial_u"]>0 and p["tau_rec_ms"]>0 and
                suppressed==int(degree[by_gid(eligible)>0].sum()), "unexpected zero release")
    def area(mask):
        if not mask.any():
            return np.zeros(len(degree))
        times = at[mask]
        suffix = kernel_tail(stop,h,tau)
        values = peaks[mask]*(suffix[np.maximum(0,start-times)]-suffix[stop-times])
        return by_gid(mask,values)
    tail = area(past)
    own = area(now)
    used = contact[pre]>0
    target_hits = np.bincount(post[used], minlength=N)
    metrics = np.stack([contact[pre],strength[pre],tail[pre]+own[pre]],axis=1)
    if targets is not None:
        # Independent reconstruction of raw four-port contacts / three-port delivered graph areas.
        hits,alpha = targets
        np.add.at(hits[:,port],post,metrics[:,:2])
        np.add.at(alpha[:,0 if port==3 else port],post,metrics[:,1:])
    require(int(metrics[:,0].sum())==current and np.all(metrics>=0.),"target accounting")
    return dict(pid=p["path_id"],path=p["name"],source=p["source"],target=p["target"],
                receptor=p["receptor"],weight_nS=p["peak_nS"],delay_ms=p["delay_ms"],
                alpha_tau_ms=tau,edges=len(pre),source_gids=int(np.count_nonzero(degree)),
                target_gids=int(len(np.unique(post))),source_spikes=int(take.sum()),
                unconnected_spikes=int(take.sum()-eligible.sum()),eligible_spikes=int(eligible.sum()),
                eligible_addresses=possible,disabled=off,zero_release=suppressed,
                positive_emitted=positive_count,pending=pending,at_stop=total(positive & (at==stop)),
                before=before,at_start=total(now & (at==start)),contacts=current,
                used_edges=int(used.sum()),used_sources=int(np.count_nonzero(contact)),
                reached_targets=int(np.count_nonzero(target_hits)),
                peak_sum_nS=float(metrics[:,1].sum()),area_nS_ms=float(metrics[:,2].sum()),
                tail_nS_ms=float(tail[pre].sum()),within_nS_ms=float(own[pre].sum()),
                first_arrival_tick=int(at[now].min()) if now.any() else None,
                last_arrival_tick=int(at[now].max()) if now.any() else None,
                status=path_status(p["peak_nS"],take.any(),eligible.any(),positive_count,before,current))


def port_outputs():
    return np.zeros((N,4,2)),np.zeros((N,3,2))


def parameters():
    return json.loads((SOURCE/"backend/neural_parameters.json").read_bytes())
