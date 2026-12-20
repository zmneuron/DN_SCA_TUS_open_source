"""Independent observation checks and source-specific endpoints for the reduced network."""
from hashlib import sha256
import math

import numpy as np

from .ports import COMPONENTS, FIELDS, port_endpoints
from .terminal import _alpha_weights

SOURCES = ("graph", "injected", "surrogate")
RAW_PORTS = (*COMPONENTS, "latin")
# No inferred voltage-clamp current for a source-specific channel.
MEASURES = tuple(x for x in FIELDS if x != "clamp_proxy_pC")
SOURCE_METRICS = tuple(
    f"{source}_{port}_{key}" for source in SOURCES
    for port in (("ex",) if source=="surrogate" else COMPONENTS) for key in MEASURES
) + tuple(f"{source}_{port}_{kind}" for source,kind in (
    ("graph","contacts"),("injected","calls")) for port in RAW_PORTS)


def _counts(backend, events, start, stop):
    """Expand spike counts at each lag across actual edges, independently of the queue.

    Fixed scaffold: every active plastic row has U>0. An initially empty
    resource pool suppresses exactly the first spike, before recovery.
    """
    n = len(backend.cells)
    totals = np.zeros((n,4),dtype=np.int64)
    first = np.full(n,stop+1,dtype=np.int64)
    t,gid = events.T
    np.minimum.at(first,gid,t)
    cache = {}
    edges = backend.edges
    for path in backend.pathways:
        if path["peak_nS"]==0:
            continue
        plastic = path["tau_rec_ms"]>0
        if plastic and (path["U"]<=0 or path["initial_u"]<=0):
            raise ValueError("unreviewed zero-probability release contract")
        lag = round(path["delay_ms"]/backend.dt_ms)
        skip = plastic and path["initial_x"]==0
        key = (lag,skip)
        if key not in cache:
            valid = (t >= start-lag) & (t < stop-lag)
            if skip:
                valid &= t != first[gid]
            cache[key] = np.bincount(gid[valid],minlength=n)
        subset = edges[edges[:,2]==path["path_id"]]
        np.add.at(totals,(subset[:,1],subset[:,4]),cache[key][subset[:,0]])
    return totals


def _gate_stats(schedule, start, stop, tau):
    """Independent analytic alpha sum over the original right-edge grid, including early tails."""
    ticks = np.asarray(schedule.arrival_ticks,dtype=np.int64)
    peaks = np.asarray(schedule.peaks,dtype=float)
    window = (ticks>=start)&(ticks<stop)
    current = ticks[window]
    gaps = np.diff(current).astype(float)
    area = 0.
    if np.any(ticks<stop):
        kept = ticks<stop
        # A difference of two long suffixes destroys the first right-edge
        # sample of a weak, recent event. Evaluate the finite interval directly.
        weights,_ = _alpha_weights(ticks[kept],schedule.dt_ms,tau,start,stop,extended=True)
        area = float(np.sum(peaks[kept].astype(np.longdouble)*weights))
    return np.array([len(current),math.fsum(peaks[window]),area,
                     current[-1] if current.size else 0,math.fsum(gaps),math.fsum(gaps*gaps),
                     np.max(peaks[window],initial=0.)])


def _match(actual, reference, label):
    if not np.allclose(actual,reference,rtol=1e-10,atol=0.):
        raise ArithmeticError("inconsistent source observations: "+label)


def _check_areas(backend,merged,individual,start):
    """Check linearity before rounding when a component is near underflow.

    Each export is still checked bit for bit against its own rounded value.
    Summing the already rounded components can falsely reject a positive
    merged area even when every component is correctly reported as zero.
    """
    low = merged<np.finfo(float).tiny
    _match(merged[~low],individual[:,~low].sum(0),"merged area")
    if not low.any():
        return 0
    guarded = backend._area_guards(start)[:,low]
    visible = np.vstack((merged[low],individual[:,low]))
    if not np.isfinite(guarded).all() or np.any(guarded<0):
        raise ArithmeticError("invalid low-range source history")
    with np.errstate(under="ignore"):
        combined = guarded[1:].sum(0)
        if not np.array_equal(np.ldexp(guarded,-256),visible):
            raise ArithmeticError("inconsistent final area rounding")
        # If neither sum can be represented, both must independently map to
        # zero. Avoid inferring relative accuracy for invisible guard digits.
        supported = (visible[0]>0)|(np.ldexp(combined,-256)>0)
    _match(guarded[0,supported],combined[supported],"merged area before rounding")
    return int(np.count_nonzero(supported))


def verify_sources(backend, events, schedule, stats, data, start):
    """Check raw multiplicities, unmerged inputs, and linearity of the merged alpha observer."""
    backend.verify_port_export(stats,data,start)
    stop = backend._tick
    raw, delivered = data["arrivals"],data["delivered"]
    graph, injected, surrogate = delivered
    if any(not np.isfinite(a).all() or np.any(a<0) for a in (raw,delivered,stats)):
        raise FloatingPointError("invalid source observation")
    if not np.array_equal(raw[0,:,:,0],_counts(backend,events,start,stop)):
        raise RuntimeError("graph contact count differs from spike/edge expansion")
    if np.any((raw[...,0]>0)!=(raw[...,1]>0)) or np.any(raw[...,0]%1):
        raise ValueError("invalid positive source count")
    expected = np.zeros_like(injected)
    if schedule.target_gids is not None:
        targets = schedule.target_gids
        for tau in np.unique(backend._fp[targets,7]):
            cells = targets[backend._fp[targets,7]==tau]
            expected[cells,0,:] = _gate_stats(schedule,start,stop,tau)
    _match(injected,expected,"external schedule and alpha history")
    if not np.array_equal(injected[:,:,[0,3,4,5]], expected[:,:,[0,3,4,5]]):
        raise RuntimeError("injected arrival clock differs from schedule")
    if np.any(raw[1,:,1:]) or not np.array_equal(raw[1,:,0,0],expected[:,0,0]):
        raise RuntimeError("unexpected external call count or receptor")
    _match(raw[1,:,0,1],expected[:,0,1],"external arrival peak")
    actual_graph = raw[0,:,:3].copy()
    if backend.mode=="MP":
        actual_graph[:,0] += raw[0,:,3]
        if np.any(surrogate):
            raise RuntimeError("rate surrogate in pulse mode")
    else:
        vl = np.zeros(len(backend.cells),dtype=bool)
        vl[backend.population_gids("VL_R")] = True
        if np.any(surrogate[~vl]) or np.any(surrogate[:,1:]):
            raise RuntimeError("surrogate outside the VL fast excitatory port")
    _match(graph[:,:,1],actual_graph[:,:,1],"graph arrival peaks")
    if (np.any(graph[:,:,0]>actual_graph[:,:,0])
            or np.any((graph[:,:,0]>0)!=(actual_graph[:,:,0]>0))):
        raise RuntimeError("impossible graph contact to bin assignment")
    _match(stats[:,:,1],delivered[:,:,:,1].sum(0),"merged peak")
    guarded = _check_areas(backend,stats[:,:,2],delivered[:,:,:,2],start)
    if (np.any(stats[:,:,0]<delivered[:,:,:,0].max(0))
            or np.any(stats[:,:,0]>delivered[:,:,:,0].sum(0))
            or np.any(stats[:,:,3]!=delivered[:,:,:,3].max(0))):
        raise RuntimeError("combined positive bins cannot be the union of arrivals")
    return dict(schema="native-source-observation/1", native_window_verified=True,
        small_areas_checked_before_rounding=guarded,
        peak_bins="Counts and peak sums use representable per-step deliveries",
        delivered_sources=SOURCES,arrival_sources=SOURCES[:2],arrival_ports=RAW_PORTS,
        arrival_columns=("positive_count","sum_peaks_nS"),start_tick=start,stop_tick=stop,
        arrivals_sha256=sha256(raw.astype("<f8",copy=False)).hexdigest(),
        delivered_sha256=sha256(delivered.astype("<f8",copy=False)).hexdigest(),
        graph_positive_contacts=int(raw[0,:,:,0].sum()), injected_positive_calls=int(raw[1,:,:,0].sum()),
        aggregated_bins=int(stats[:,:,0].sum()),graph_bins=int(graph[:,:,0].sum()),
        injection_bins=int(injected[:,:,0].sum()),surrogate_bins=int(surrogate[:,:,0].sum()),
        graph_contacts_verified_from_spikes=True,synthetic_gate_history_checked=True,
        vl_latin="included_in_fast_ex" if backend.mode=="MP" else "replaced_by_rate_surrogate",
        current_command_excluded=True,physiological_event_rate=False,biological_validation=False)


def source_endpoints(data,groups,dt_ms,duration_ms):
    """Per-cell delivered ports and pre-merge counts. Never pool them as EPSC/IPSC counts."""
    n=len(groups["total"])
    active = np.ones(n,dtype=bool)
    active[groups["Ia"]]=active[groups["Skin"]]=False
    lat,vl = (np.zeros(n,dtype=bool) for _ in range(2))
    lat[groups["Lat_E_L"]]=True
    vl[groups["VL_R"]]=True
    out={}
    for i,source in enumerate(SOURCES):
        measures=port_endpoints(data["delivered"][i],groups,dt_ms,duration_ms)
        for port in (("ex",) if i==2 else COMPONENTS):
            for field in MEASURES:
                x=measures[f"{port}_{field}"]
                out[f"{source}_{port}_{field}"]=np.where(vl,x,np.nan) if i==2 else x
        if i==2:
            continue
        kind="contacts" if i==0 else "calls"
        for j,port in enumerate(RAW_PORTS):
            support=vl if j==3 else lat if j==2 else active
            out[f"{source}_{port}_{kind}"]=np.where(support,data["arrivals"][i,:,j,0],np.nan)
    return out
