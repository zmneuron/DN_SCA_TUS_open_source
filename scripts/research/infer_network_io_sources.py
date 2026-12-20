"""Compute candidate IO sources from a fixed view that omits all IO target addresses."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import itertools
import json
import math
from pathlib import Path

import numpy as np

from scripts.research import network_rescore as frozen, network_spike_support as utils
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, npz, save
from scripts.research.network_spike_support import require, write_table

HERE = RESEARCH/"cycle_13"
W = RESEARCH/"cycle_12"
GRAPH = W/"entry_01"
PLAN = HERE/"io_protocol.md"
LOCKS = {
    GRAPH:"00b0edf7cf7f814f2c7e22e249f24849402cd3d468a86be1fe00f420e844e786",
    W/"mf_01":"86c0db6a8f1f7509c1e47191b84b92030ab09d2aa9ff4d5cc5afdb890c0d25e5",
    W/"bridge_01":"f95d2e305cf0d3b28e7eb85ebd666fdc2ef41ff082b4ca9e2928ebad02d554b5",
    RESEARCH/"cycle_10/late_01":"8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3",
}
BATCH = dict(zip(("switch","bridge","other"),list(LOCKS)[1:]))
PC = 1222
IO = 1956
N_PC,N_IO = 360,112
MASKS = ("counts","both","reset_io","include_stop_io")
TOL = 1e-10


def view():
    """Only expose non-IO PC afferents to the candidate algorithm."""
    info = json.loads((GRAPH/"backend_inventory.json").read_bytes())
    paths = info["pathways"]
    config = [(k,p["source"],p["peak_nS"],p["delay_ms"],p["initial_x"],p["U"],p["tau_rec_ms"],p["tau_fac_ms"])
              for k,p in enumerate(paths) if p["target"]=="PC_L" and p["receptor"]=="EX"]
    require(config==[(0,"MF_L",.5,4.5,0.,.3,400.,0.),(6,"IO_L",30.,4.,0.,.9,100.,0.),
                     (45,"Granule_L",.5,2.,1.,0.,0.,0.)],"changed afferent defaults")
    gids = {r["name"]:(r["gid_first"],r["count"]) for r in info["populations"]}
    require([gids[k] for k in ("PC_L","IO_L","MF_L","Granule_L")]==[
        (PC,N_PC),(IO,N_IO),(0,100),(100,1000)],"population order")
    with np.load(GRAPH/"backend.npz",allow_pickle=False) as archive:
        edges = archive["edges"]
        known = []
        for pid,start,n,factor in ((0,0,100,35),(45,100,1000,6)):
            pairs = edges[edges[:,2]==pid,:2].copy()
            src,post = pairs[:,0]-start,pairs[:,1]-PC
            require(len(src)==N_PC*factor and np.all((src>=0)&(src<n)) and
                    np.array_equal(np.bincount(post),np.full(N_PC,factor)),"nuisance paths")
            known.append(src[np.argsort(post,kind="stable")].reshape((N_PC,factor)))
    return tuple(known),info["contract"]["topology_sha256"]


def archives(stage):
    folder = BATCH[stage]
    if stage=="other":
        for method,step in itertools.product(("euler","exponential_midpoint"),(1000,500,250)):
            name = f"{method}_{step}"
            with gzip.open(folder/name/"exchange.json.gz") as raw:
                data = json.load(raw)["state_receipts"]
            for state in ("DD","UD","DU","UU"):
                yield name+"_"+state,name,state,data[state],folder/name/(state+".npz")
    else:
        skip = {"1111","0111","1100","0100"}
        states = sorted({"".join(s) for s in itertools.product("01",repeat=4)}-skip)
        for bg,bits in itertools.product(("rest","driven"),states if stage=="switch" else ["0111","1111"]):
            d = folder/(bg+"_"+bits)
            yield d.name,bg,bits,json.loads((d/"record.json").read_bytes()),d/"ports.npz"


def read_inputs(stage,topology,bg,state,r,path):
    other = stage=="other"
    par = r["overrides"]["pathways"]
    if other:
        solver,h = bg.rsplit("_",1)
        h = int(h)/10000.
        seed,start_ms,end_ms = 202612271,2000.,5000.
        require(par=={"purkinje_to_dn_excitatory_glutamatergic":1.1 if state[0]=="D" else .9}
                and r["overrides"]["intrinsic"]=={"Lat_E_L":{"bias_pA":185. if state[1]=="D" else 190.}},
                "unknown synthetic exchange")
        a = c = True
    else:
        h,solver,seed,start_ms,end_ms = .1,"euler",20261219,1000.,2000.
        names = (("mossy_fibers_to_purkinje",),("MF_to_Granule",),("Granule_to_PC",),
                 ("Basket_to_PC","Stellate_to_PC"))
        require(par=={name:0. for k,opts in zip(state,names,strict=True) if k=="0" for name in opts}
                and not r["overrides"]["intrinsic"],"switch mismatch")
        a,c = state[0]=="1",state[2]=="1"
    po = r["port_observation"]
    sp = po["source_split"]
    left,right = round(start_ms/h),round(end_ms/h)
    require((r["graph"]["topology_sha256"],r["graph"]["structure_seed"],r["seed"])==(topology,20261219,seed)
            and r["dt_ms"]==h and r["exchange_ms"]==.5 and r["duration_ms"]==end_ms
            and (po["start_ms"],po["stop_ms"],sp["start_tick"],sp["stop_tick"])==(start_ms,end_ms,left,right)
            and r["mode"]=="MP" and r["numerics"]["membrane_solver"]==solver and
            r["condition"]=="D_sham" and r["tus_route"]=="sham" and r["waveform_drive"] is None and
            r["animal_count"]==0 and not r["biological_validation"] and r["behavior"]["incomplete"]
            and r["behavior"]["valid_steps"]==0,"scope, topology or clock")
    require(sp["arrival_ports"]==["ex","in","slow","latin"] and sp["arrival_sources"]==["graph","injected"]
            and sp["arrival_columns"]==["positive_count","sum_peaks_nS"], "wrong channels")
    with np.load(path,allow_pickle=False) as run:
        ev,arr = run["events"],run["arrivals"]
    utils.validate_events(ev,2576,right,r["spike_sha256"])
    require(len(ev)==r["n_spikes"] and arr.shape==(2,2576,4,2) and not arr[1].any() and
            sha256(arr.tobytes()).hexdigest()==sp["arrivals_sha256"], "raw bytes")
    return h,left,right,a,c,ev,arr[0,PC:PC+N_PC,0].copy()


def releasing_train(t,h,lag,start,stop,peak,u,tau):
    """Return count and total peak, plus explicitly incorrect history and endpoint variants."""
    times = np.asarray(t)
    require(times.ndim==1 and (len(times)==0 or
            (times.dtype.kind in "iu" and times[0]>0 and times[-1]<=stop and np.all(np.diff(times.astype(np.int64))>0)))
            and 0<=start<stop and h>0 and lag>=1 and tau>0 and 0<u<=1 and peak>0,"release arguments")
    t = times.tolist()
    arrived = np.array(t,dtype="i8")+lag
    def sequence(train):
        if len(train)<2:
            return [0.]*len(train)
        restored = 0.
        strengths = [0.]
        for prev,now in zip(train,train[1:]):
            # Work in recovered resource after spike, avoiding 1 minus a near-one exponential.
            restored += (1.-restored)*(-math.expm1(-(now-prev)*h/tau))
            strengths.append(peak*(restored*u))
            restored *= 1.-u
        return strengths
    begin,end,closed = (int(np.searchsorted(arrived,x)) for x in (start,stop,stop+1))
    values = sequence(t)
    def aggregate(v):
        return [sum(x>0 for x in v),math.fsum(v)]
    return np.asarray([aggregate(values[begin:end]),aggregate(sequence(t[begin:end])),
                       aggregate(values[begin:closed])])


def source_signals(ev,h,left,right,a,c,afferents):
    mf,gr = afferents
    t,gid = ev.T
    lag_m,lag_c,lag_i = [round(d/h) for d in (4.5,2.,4.)]
    offsets = np.zeros((N_PC,2))
    def trains(start,n):
        rows = ev[(gid>=start)&(gid<start+n)]
        rows = rows[np.argsort(rows[:,1],kind="stable")]
        return np.split(rows[:,0],np.cumsum(np.bincount(rows[:,1]-start,minlength=n))[:-1])
    if a:
        x = np.asarray([releasing_train(arr,h,lag_m,left,right,.5,.3,400.)[0] for arr in trains(0,100)])
        offsets += x[mf].sum(axis=1)
    if c:
        ticks = (t>=left-lag_c)&(t<right-lag_c)
        cnt = np.bincount(gid[ticks],minlength=2576)[100:1100]
        offsets += cnt[gr].sum(axis=1)[:,None]*np.array([1.,.5])
    ios = trains(IO,N_IO)
    released = np.asarray([releasing_train(arr,h,lag_i,left,right,30.,.9,100.) for arr in ios])
    n = np.asarray([len(arr) for arr in ios],dtype="<i4")
    # A conservative certificate. Equality of complete positive histories follows
    # if both trains have <=1 spike or their full spike lists are identical.
    identities = np.array([sha256(arr.astype("<i4",copy=False).tobytes() if len(arr)>=2 else b"").hexdigest()
                           for arr in ios],dtype="U64")
    return offsets,released,n,identities


def compatible(measured,offsets,signals):
    for v in (measured,offsets,signals):
        require(np.all(np.isfinite(v)) and np.min(v)>=0. and np.all(v[...,0]==np.floor(v[...,0]))
                and np.all((v[...,0]>0)==(v[...,1]>0)), "native contacts or peak")
    pred = signals[None,:,:,:]+offsets[:,None,None,:]
    equal = pred[...,0]==measured[:,None,None,0]
    err = np.abs(pred[...,1]-measured[:,None,None,1])/np.maximum(1.,measured[:,None,None,1])
    joined = equal&(err<=TOL)
    return np.concatenate((equal[:,:,0:1],joined),axis=2).transpose(2,0,1)

def score(mask):
    m = mask.sum(axis=1)
    return dict(empty=int((m==0).sum()),singleton=int((m==1).sum()),ambiguous=int((m>1).sum()),
                histogram=json.dumps(dict(sorted(Counter(m.tolist()).items()))))


def run(out,stage):
    inputs = {p.name:frozen.verify_inputs(p,LOCKS[p]) for p in (GRAPH,BATCH[stage])}
    afferents,topo = view()
    readings,packets,mask_rows = [],[],[]
    for label,bg,state,r,path in archives(stage):
        h,left,right,a,c,ev,y = read_inputs(stage,topo,bg,state,r,path)
        offset,sig,n,dig = source_signals(ev,h,left,right,a,c,afferents)
        mask = compatible(y,offset,sig)
        packets.append((mask,y,offset,sig,n,dig))
        readings.append(dict(case=label,setting=bg,switch_or_state=state,events=len(ev),seed=r["seed"],
                             dt_ms=h,observed_start_tick=left,stop_tick=right,A=a,C=c,
                             io_no_spikes=int((n==0).sum()),io_one_spike=int((n==1).sum()),
                             io_no_window_release=int((sig[:,0,0]==0).sum()),
                             spike_sha256=r["spike_sha256"],archive_sha256=hash_file(path)))
    require(len(readings)==len({r["case"] for r in readings})==(4 if stage=="bridge" else 24),"case count")
    masks,measured,nuisance,signals,io_spikes,digests = (np.stack(x) for x in zip(*packets,strict=True))
    groups = {"all":np.ones(len(readings),dtype=bool)}
    for field in ("setting","switch_or_state"):
        for label in sorted({r[field] for r in readings}):
            groups[field+"_"+label] = np.array([r[field]==label for r in readings])
    groups.update({r["case"]:np.arange(len(readings))==i for i,r in enumerate(readings)})
    if stage=="switch":
        groups["no_other_ex"] = np.array([not r["A"] and not r["C"] for r in readings])
    for label,sel in groups.items():
        require(sel.any(),"empty condition")
        for k,method in enumerate(MASKS):
            mask_rows.append(dict(group=label,method=method,records=int(sel.sum()),**score(masks[sel,k].all(axis=0))))
    case_names = [r["case"] for r in readings]
    write_table(out/"cases.csv",readings)
    write_table(out/"sizes.csv",mask_rows)
    npz(out/"sets.npz",case_names=np.array(case_names),methods=np.array(MASKS),selectors=np.array(list(groups)),
        included=np.stack(list(groups.values())),candidates=masks,measured=measured,non_io_totals=nuisance,
        io_observations=signals,io_spike_counts=io_spikes,full_history_digest=digests)
    summary = [r for r in mask_rows if r["group"] in ("all","no_other_ex")]
    save(out/"receipt.json",dict(context(__file__,PLAN,frozen.__file__,utils.__file__,
                GRAPH/"sha256.json",BATCH[stage]/"sha256.json"),input_files=inputs,stage=stage,
        cases=len(readings),topology=topo,events=sum(x["events"] for x in readings),aggregate=summary,
        peak_scaled_limit=TOL,known_to_inverse=["IO spike histories","MF and Granule spikes and addresses",
            "release rules","native aggregate EX count and peak sum"],used_io_targets_in_inverse=False,
        all_targets_scored=False,biological_inference=False,simulations_executed=0))
    index(out)
    print(stage,len(readings),"candidates per PC before revealing registered targets")
    for row in summary:
        print(row["group"],row["method"],row["histogram"])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage",choices=tuple(BATCH),required=True)
    p.add_argument("--output",type=Path,required=True)
    args = p.parse_args()
    run(fresh(args.output),args.stage)
