"""Read native port archives without importing the simulator. Compare events to a frozen graph."""
import argparse
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from types import SimpleNamespace
import zipfile

import numpy as np
import scipy
from scipy.integrate import solve_ivp

from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, npz, save
from scripts.research.reconstruct_network_ports import native_arrivals, port_stats

D=RESEARCH/"cycle_07"
E=RESEARCH/"cycle_08"
ARCHIVE=D/"solver_peer_cache.zip"
META=ARCHIVE.with_suffix(".json")
DTS=(.1,.05,.025)
TARGET="Lat_E_L"
OLD=D/"solver_peer"/"evidence"/"pulses.csv"


def arrays(path):
    with np.load(path,allow_pickle=False) as table:
        return {k:table[k] for k in table.files}


def digest(matrix):
    return sha256(matrix.tobytes()).hexdigest()


def write(path,rows):
    with path.open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def relative(a,b):
    return float(np.max(abs(a-b)/np.maximum(1.,abs(b))))


def pulses(h,gain):
    # Independent grid-aligned rectangles, with width 0.5 ms over 60 cycles.
    steps=round(1./h)
    return {(start*steps)+k:500.*gain/(steps//2)
            for start in range(20,80) for k in range(1,1+steps//2) if gain}


def graph_reference(net,events,start,stop):
    stats,_=port_stats(net,events,stop,start=start)
    contacts=np.zeros((2576,4,2))
    ports={p["name"]:("EX","IN","SLOW","LATIN").index(p["receptor"]) for p in net.pathways}
    for name,_,ids,ticks,weights in native_arrivals(net,events,stop):
        keep=ticks>=start
        contacts[:,ports[name],0]+=np.bincount(ids[keep],minlength=2576)
        contacts[:,ports[name],1]+=np.bincount(ids[keep],weights=weights[keep],minlength=2576)
    return stats,contacts


def gate_checks(cache,source):
    original=arrays(io.BytesIO(cache.read("graph.npz")))
    info=json.loads(cache.read("graph.json"))
    net=SimpleNamespace(cells=range(2576),edges=original["edges"],_fp=original["params"],
                        pathways=info["pathways"],mode="MP")
    gids=np.asarray(info["groups"][TARGET],int)
    old={(float(r["dt_ms"]),r["drive"]):r for r in csv.DictReader(OLD.open())}
    results=[]; checks={}
    for h in DTS:
        stop,start=round(100./h),round(20./h)
        net.dt_ms=h
        saved={}
        for kind,gain in (("zero",0.),("tiny",1e-100),("standard",1e-5)):
            key=f"20261219-{round(h*10000)}-{kind}"
            ref=old[(h,kind)]
            r=json.loads((source/(key+".json")).read_bytes())
            gate=r["exposure_delivery"]
            meta=r["port_observation"]["source_split"]
            a=arrays(source/(key+".npz"))
            archived=arrays(io.BytesIO(cache.read(key+".npz")))
            row={k:np.array_equal(a[k],v) for k,v in archived.items()}
            events=np.column_stack((a["tick"],a["gid"])).astype("<i4")
            stamp=digest(events)
            row["raster"]=stamp==ref["spike_sha256"]==r["spike_sha256"]
            row["schedule"]=gate["scheduled_spatial_tick_peak_sha256"]==ref["scheduled_sha256"]
            row["scope"]=(r["animal_count"]==0 and not r["biological_validation"] and
                r["disease_status"]=="unparameterized_neutral" and r["behavior"]["incomplete"] and
                r["behavior"]["valid_steps"]==0)
            row["digests"]=(digest(a["arrivals"])==meta["arrivals_sha256"] and
                digest(a["delivered"])==meta["delivered_sha256"] and
                digest(a["stats"])==r["port_observation"]["stats_sha256"])
            row["cycles"]=gate["gate_onsets"]==gate["cycle_starts"]==60 and gate["on_ms"]==30.
            row["continuous_centroid"]=gate["continuous_time_centroid_ms"]==49.75
            stamps=pulses(h,gain)
            row["submitted"]=gate["native_injection_count"]==len(stamps)*225 and gate["native_queue_verified"]
            row["timing"]=(gate["first_arrival_tick"]==min(stamps,default=None)
                        and gate["last_arrival_tick"]==max(stamps,default=None)
                        and gate["pending_events_per_cell"]==0
                        and gate["integrated_events_per_cell"]==len(stamps))
            centroid=gate["integrated_peak_centroid_ms"]
            row["pulse_moment"]=(centroid is None if not gain else
                                  math.isclose(centroid,49.75+h/2,abs_tol=1e-12,rel_tol=0))
            if stamp not in saved:
                saved[stamp]=graph_reference(net,events,start,stop)
            graph,contacts=saved[stamp]
            injected,_=port_stats(net,events,stop,start=start,extra=(gids,stamps),only={"no_path"})
            a_graph,a_ext,rate=a["delivered"]
            row["graph_counts"]=np.array_equal(a["arrivals"][0,:,:,0],contacts[:,:,0])
            row["graph_peaks"]=relative(a["arrivals"][0,:,:,1],contacts[:,:,1])<=1e-10
            row["graph_stats"]=relative(a_graph,graph)<=1e-10
            row["graph_clock"]=np.array_equal(a_graph[:,:,[0,3,4,5]],graph[:,:,[0,3,4,5]])
            row["injected"]=np.allclose(a_ext,injected,atol=0,rtol=1e-10)
            row["injected_clock"]=np.array_equal(a_ext[:,:,[0,3,4,5]],injected[:,:,[0,3,4,5]])
            raw=np.zeros_like(contacts)
            raw[gids,0,:]=[len(stamps),math.fsum(stamps.values())]
            row["injected_raw"]=np.allclose(a["arrivals"][1],raw,atol=0,rtol=1e-10)
            row["no_surrogate"]=not np.any(rate)
            row["sum"]=relative(a["stats"][:,:,1:3],(graph+injected)[:,:,1:3])<=1e-10
            row["no_target_graph_bins"]=not np.any(graph[gids,0,0])
            row["ex_count"]=np.all(a_ext[gids,0,0]==round(30./h)*int(gain>0.))
            if kind=="zero":
                base=a_graph.copy(),a["arrivals"][0].copy(),stamp
            elif kind=="tiny":
                row["zero_vs_tiny"]=np.array_equal(base[0],a_graph) and np.array_equal(
                    base[1],a["arrivals"][0]) and stamp==base[2]
            loc=np.isin(a["gid"],gids)&(a["tick"]>start)&(a["tick"]<=stop)
            row["lat_spikes"]=int(loc.sum())==int(ref["lat_window_spikes"])
            checks[key]={k:bool(v) for k,v in row.items()}
            results.append(dict(dt_ms=h,gain_case=kind,gate_onsets=gate["gate_onsets"],on_ms=gate["on_ms"],
                first_ms=min(stamps)*h if stamps else None,last_ms=max(stamps)*h if stamps else None,
                gate_centroid_ms=gate["continuous_time_centroid_ms"],arrival_centroid_ms=centroid,
                input_bins_per_cell=int(a_ext[gids[0],0,0]),input_bins_hz=float(a_ext[gids[0],0,0]*1000/80),
                peak_nS=float(a_ext[gids[0],0,1]),area_nS_ms=float(a_ext[gids[0],0,2]),
                graph_ex_target_contacts=int(contacts[gids,0,0].sum()),lat_spikes=int(loc.sum()),
                graph_contacts_all=int(contacts[:,:,0].sum()),graph_bins_all=int(graph[:,:,0].sum()),
                graph_peak_error=relative(a["arrivals"][0,:,:,1],contacts[:,:,1]),
                graph_stats_error=relative(a_graph,graph),matched_original=row["raster"],passed=all(row.values())))
    return results,checks


def solve():
    # Current in pA, potential in mV, time in ms. Explicit impulse times, unconnected soma.
    starts=np.arange(20.5,80.,1.)
    ts=np.arange(1,4001)/40
    potential=np.zeros_like(ts)
    v=[-65.]
    def rhs(t,y):
        z=np.maximum((t-starts)/1.2,0.)
        ge=.005*float(np.sum(z*np.exp(1.-z)))
        return [(7.1*(-65.-y[0])-ge*y[0])/142.]
    for left,right in zip([0.,*starts],[*starts,100.]):
        mask=(ts>left)&(ts<=right)
        r=solve_ivp(rhs,[left,right],v,t_eval=ts[mask],method="DOP853",atol=1e-13,rtol=1e-13,max_step=.25)
        if not r.success:
            raise RuntimeError(r.message)
        potential[mask]=r.y[0]
        v=r.y[:,-1]
    lag=np.maximum((ts[:,None]-starts[None,:])/1.2,0.)
    g=.005*np.sum(lag*np.exp(1.-lag),axis=1)
    return ts,potential,g


def fixed_checks(source,folder):
    t,v,g=solve()
    npz(folder/"reference.npz",time_ms=t,voltage_mV=v,conductance_nS=g)
    rows=[]; checks={}
    for solver in ("euler","exponential_midpoint"):
        errors=[]
        for h in DTS:
            k=f"fixed-{round(h*10000)}-{solver}"
            r=json.loads((source/(k+".json")).read_bytes())
            a=arrays(source/(k+".npz"))
            gids=a["targets"]
            stride=round(h/.025)
            take=slice(stride-1,None,stride)
            spikes=int(np.isin(a["events"][:,1],gids).sum())
            vg=float(np.max(abs(a["g"]-g[take])))
            vv=float(np.max(abs(a["voltage"]-v[take])))
            errors.append(vv)
            src=a["delivered"][1]
            delivered=a["injected_ticks"]*h
            row=dict(timing=np.allclose(delivered,np.arange(20.5,80.,1.),atol=1e-12,rtol=0),
                addresses=r["native_calls"]==13500 and len(gids)==225,
                area=abs(math.fsum(a["g"])*h-src[gids[0],0,2])<=1e-10,
                peak=np.allclose(src[gids,0,1],.3,rtol=1e-12,atol=0),
                count=np.all(src[gids,0,0]==60),quiescent=spikes==0,alpha=vg<=1e-10,
                parameters=(r["params"][:3]==[142.,7.1,-65.] and r["params"][6:8]==[0.,1.2]
                        and r["params"][10]==-65. and not any(r["pathways_nS"].values())),
                isolation=not np.any(a["delivered"][[0,2]]) and np.array_equal(src,a["stats"]))
            checks[k]={key:bool(x) for key,x in row.items()}
            rows.append(dict(dt_ms=h,solver=solver,first_ms=delivered[0],last_ms=delivered[-1],
                centroid_ms=np.mean(delivered),target_spikes=spikes,max_voltage_error_mV=vv,
                max_conductance_error_nS=vg,terminal_g_nS=a["g"][-1],area_nS_ms=math.fsum(a["g"])*h,
                post_gate_area_nS_ms=math.fsum(a["g"][round(80/h):])*h,passed=all(row.values())))
        checks[solver]={"convergence":errors[0]>errors[1]>errors[2] and errors[2]<.1}
    return rows,checks


def run(source,folder):
    folder=fresh(folder)
    meta=json.loads(META.read_bytes())
    if hash_file(ARCHIVE)!=meta["sha256"]:
        raise ValueError("reference archives changed")
    for name,entry in json.loads((source/"sha256.json").read_bytes()).items():
        if hash_file(source/name)!=entry["sha256"]:
            raise ValueError(name)
    with zipfile.ZipFile(ARCHIVE) as cache:
        gate,c1=gate_checks(cache,source)
    write(folder/"gates.csv",gate)
    fixed,c2=fixed_checks(source,folder)
    write(folder/"fixed.csv",fixed)
    checks={**c1,**c2}
    failed=[(k,j) for k,row in checks.items() for j,v in row.items() if not v]
    save(folder/"receipt.json",dict(context(__file__,E/"protocol.md",META,OLD,source/"sha256.json",
          Path(__file__).with_name("reconstruct_network_ports.py")),source_version=json.loads(
          (source/"receipt.json").read_bytes())["git_base"],legacy_version=meta["commit"],scipy=scipy.__version__,
          engineering_only=True,checks=checks,passed=not failed,failed=failed))
    index(folder)
    print("checks",sum(len(row) for row in checks.values()),"failures",failed)
    return int(bool(failed))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    raise SystemExit(run(args.source,args.output))
