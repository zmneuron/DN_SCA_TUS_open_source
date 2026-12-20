"""Offline comparison of MF path switches across two archived code versions.

Only the event and port archives are loaded. The network runner, C kernel and
command generator are not imported. Times are integer ticks, all intervals in ms.
"""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import itertools
import json
import math
from pathlib import Path

import numpy as np

from scripts.research import (network_spike_support as tables, network_rescore as archive,
                              network_path_activity as pathaudit)
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, npz, save
from scripts.research.network_spike_support import require, write_table, gid_digest, score_window

HERE = RESEARCH/"cycle_12"
LEGACY = RESEARCH/"cycle_02/lat_v2"
OLD_PATHS = HERE/"path_01"
INPUT = RESEARCH/"cycle_10/entry_01"
HASHES = {LEGACY:"2e1b9e5ca4f8eb997997a06b3f76a831532710b74c84eba99630756ce35943ca",
          OLD_PATHS:"d344a366f32a32188073eb1418bce02847920c6d6173ba11351c8ef727186c81",
          INPUT:"c66d6948d45825b029af458b7c9922368d7a189b71a7462c57c7d7df3aa2e9e4"}
CELLS = tuple(format(k,"04b") for k in range(16))
DRIVES = ("rest","driven")
SPANS = ((0,10000),(10000,20000),(0,20000))
GROUPS = ("PC_L","Lat_E_L")
STEP = .1
ROUTES = ("A","B","C","D")
GRAN = ("Granule_L","Basket_L","Stellate_L")
ANCHORS = {"1111":"intact","0111":"drop_direct_MF_PC","1100":"drop_relay_PC","0100":"drop_both_MF_PC"}
TAGS = ((0,),(43,),(45,),(48,49))
TERMS = ("0111","1011","1101","1110","1100")
SUPPORT = (3,11,31)


def input_bytes(group):
    """Independently enumerate old 0.5 ms blocks and expanded command hashes."""
    single,expanded = sha256(),sha256()
    for k in range(4000):
        if group=="rest":
            row = np.zeros(29)
        else:
            phase = 2*np.pi*((k%200)/200+np.arange(4)/4)
            spindle = .5+.45*np.sin(phase[:,None]+np.arange(4))
            row = np.r_[phase,spindle.ravel(),.5+.4*np.cos(phase),.5*np.sin(phase),.85]
        payload = row.astype("<f8").tobytes()
        single.update(payload)
        expanded.update(payload*5)
    return single.hexdigest(),expanded.hexdigest()


def locate(src,drive,bits):
    if bits in ANCHORS:
        key = f"{ANCHORS[bits]}_{drive}_20261219_0.1_2000"
        data = json.loads((LEGACY/(key+".json")).read_bytes())
        require(data["key"]==ANCHORS[bits] and data["driven"]==(drive=="driven"),"archive label")
        return key,data["receipt"],LEGACY/(key+".npz")
    p = src/(drive+"_"+bits)
    status = json.loads((p/"status.json").read_bytes())
    require(status["complete"] and (status["drive"],status["switches"])==(drive,bits),"failed cell")
    return p.name,json.loads((p/"record.json").read_bytes()),p/"ports.npz"


def check_trial(r,paths,fp_hash,hashes,bits):
    cuts = {paths[k]["name"]:0. for bit,switch in zip(bits,TAGS) if bit=="0" for k in switch}
    require(r["overrides"]["pathways"]==cuts and not r["overrides"]["intrinsic"]
            and r["disease_status"]==("profiled_hypothesis" if cuts else "unparameterized_neutral")
            and r["condition"]=="D_sham" and r["tus_route"]=="sham" and not r["tus_active_blocks"]
            and r["tus_gain_nS_per_pa"]==0 and r["duration_ms"]==2000 and r["dt_ms"]==STEP
            and r["seed"]==20261219 and r["exchange_ms"]==.5,"not matched")
    require(r["external_input_sha256"]==hashes[0] and r["graph"]["effective_cells_sha256"]==fp_hash,
            "command or cell identity")
    if bits not in ANCHORS:
        require(r["command_clock"]["expanded_sha256"]==hashes[1] and
                r["numerics"]["membrane_solver"]=="euler" and not r["numerics"]["updates_over_one"] and
                r["terminal_projection"]["checked_from_spikes"] and r["terminal_window_ms"]==[1000.,2000.],
                "new observer or command mismatch")


def detached_granule(fp,ids,stop=20000):
    """Discrete passive LIF inverse including all complete refractory steps."""
    cap,gl,leak,threshold,reset,refr,bias = fp[ids,:7].T
    equilibrium = leak+bias/gl
    require(np.all(equilibrium>threshold) and np.all((0<gl*STEP/cap)&(gl*STEP/cap<1)),
            "passive autonomous crossing assumptions violated")
    def crossing(initial):
        require(np.all(initial<threshold),"start at or above threshold")
        ratio = (equilibrium-threshold)/(equilibrium-initial)
        return np.ceil(np.log(ratio)/np.log1p(-gl*STEP/cap)).astype(int)
    first = crossing(fp[ids,10])
    cycle = np.rint(refr/STEP).astype(int)+crossing(reset)
    times = [np.arange(k,stop+1,j,dtype=np.int32) for k,j in zip(first,cycle)]
    gid = np.repeat(ids,[len(row) for row in times])
    t = np.concatenate(times)
    return np.column_stack((t,gid))[np.lexsort((gid,t))].astype("<i4"),first,cycle


def signatures(ev,groups,reference):
    hashes = {}
    for k in ("MF_L","Golgi_L","Ia","Skin",*GRAN):
        ix = groups[k]
        which = (ev[:,1]>=ix[0])&(ev[:,1]<=ix[-1])
        hashes[k] = gid_digest(ev[which])
        if k=="Granule_L" and reference is not None:
            require(np.array_equal(ev[which],reference), "detached Granule spike train mismatch")
        if k=="Golgi_L":
            require(not np.any(which),"unexpected Golgi spike")
    ignore = np.zeros(2576,bool)
    for k in GRAN:
        ignore[groups[k]]=True
    hashes["outside_relays"] = gid_digest(ev[~ignore[ev[:,1]]])
    return hashes


def verify_bridge(cells,rows):
    """Predeclared equality controls, made without selecting on their results."""
    def same(k,scope,sub):
        require(sub, "empty equality reference")
        values = {cells[x][k] for x in sub}
        rows.append(dict(group=k,scope=scope,cases=len(sub),unique=len(values),
                         first_digest=cells[sub[0]][k],passed=len(values)==1))
    for drive in DRIVES:
        keys = [(drive,k) for k in CELLS]
        for target in ("MF_L","Golgi_L","Ia","Skin"):
            same(target,drive,keys)
        for b in "01":
            ids = [q for q in keys if q[1][1]==b]
            for target in GRAN:
                same(target,drive+".B"+b,ids)
        for a in "01":
            same("outside_relays",drive+".A"+a+".C0D0",[(drive,a+b+"00") for b in "01"])
    for target in GRAN:
        same(target,"all.B0",[x for x in cells if x[1][1]=="0"])
    return all(r["passed"] for r in rows)


def ordered_terms():
    """Every simple difference and conditional finite difference for the four bits."""
    for count in range(1,5):
        for subset in itertools.combinations(range(4),count):
            fixed = [i for i in range(4) if i not in subset]
            for anchor in itertools.product("01",repeat=len(fixed)):
                template = ["*"]*4
                for i,c in zip(fixed,anchor):
                    template[i] = c
                scores = {}
                for code in CELLS:
                    if all(code[k]==c for k,c in zip(fixed,anchor)):
                        scores[code] = (-1)**sum(code[k]=="0" for k in subset)
                label = "".join(ROUTES[i] for i in subset)
                yield label,"".join(template),scores
    yield "CD_joint","11(00,11)",{"1111":1,"1100":-1}


def difference(means,signs):
    if any(means[b] is None for b in signs):
        return None
    return math.fsum(signs[b]*means[b] for b in signs)


def cell_average(values,ids):
    return math.fsum(values[ids])/len(ids) if len(ids) else None


def summarize(packets,groups,drive,span,summaries,contrasts):
    shared = dict(drive=drive,start_ms=span[0]*STEP,stop_ms=span[1]*STEP)
    for pop,ids in groups.items():
        if pop=="total":
            continue
        support = {b:packets[b]["spike_count"][ids] for b in CELLS}
        all_min = np.minimum.reduce(list(support.values()))
        live = {k:ids[all_min>=k] for k in SUPPORT}
        for b in CELLS:
            data = packets[b]
            table = tables.support_row(data["spike_count"],data["third_tick"],STEP,ids)
            current = dict(**shared,bits=b,population=pop,**table,
                           mean_hz=cell_average(data["firing_rate_hz"],ids))
            for threshold in SUPPORT:
                for tag,selected in (("available",ids[support[b]>=threshold]),("common16",live[threshold])):
                    label = f"{tag}_{threshold}"
                    current[label+"_n"] = len(selected)
                    current[label+"_sha256"] = gid_digest(selected)
                    for k in ("isi_cv","cv2"):
                        current[label+"_"+k] = cell_average(data[k],selected)
            summaries.append(current)
        if pop not in GROUPS:
            continue
        samples = [("spikes","all",0,{b:int(support[b].sum()) for b in CELLS},len(ids)),
                   ("firing_rate_hz","all",0,
                   {b:cell_average(packets[b]["firing_rate_hz"],ids) for b in CELLS},len(ids))]
        for threshold in SUPPORT:
            for metric in ("isi_cv","cv2"):
                for scope in ("available","common16"):
                    def selected(b):
                        return ids[support[b]>=threshold] if scope=="available" else live[threshold]
                    samples.append((metric,scope,threshold,
                                   {b:cell_average(packets[b][metric],selected(b)) for b in CELLS},
                                   None if scope=="available" else len(live[threshold])))
        for label,template,signs in ordered_terms():
            for metric,scope,threshold,v,count in samples:
                val = difference(v,signs)
                contrasts.append(dict(**shared,population=pop,term=label,pattern=template,
                    metric=metric,sample=scope,min_spikes=threshold,n_fixed=count,
                    positive="|".join(k for k in signs if signs[k]==1),
                    negative="|".join(k for k in signs if signs[k]==-1),value=val))

BRIDGE = HERE/"bridge_01"
HASHES[BRIDGE] = "f95d2e305cf0d3b28e7eb85ebd666fdc2ef41ff082b4ca9e2928ebad02d554b5"


def port_differences(x,y,kind):
    """Do not let a small absolute error hide a missing or spurious positive."""
    require(x.shape==y.shape and np.isfinite(x).all() and np.all(x>=0),"port shape or value")
    delta = np.abs(x-y)/np.maximum(1.,np.abs(y))
    presence = (x>0)!=(y>0)
    failures = presence|(delta>1.e-10)
    if kind=="arrivals":
        failures[:,:,0] |= x[:,:,0]!=y[:,:,0]
    entries = []
    for gid,port,k in np.argwhere(failures):
        pos = gid,port,k
        entries.append(dict(kind=kind,gid=int(gid),port=int(port),column=int(k),
            reference=float(x[pos]),native=float(y[pos]),presence_failure=bool(presence[pos]),
            scaled_error=float(delta[pos])))
    return float(np.max(delta)),entries


def observations(path,r,events,hits,alpha):
    with np.load(path,allow_pickle=False) as z:
        require(np.array_equal(z["events"],events), "raster changed")
        stats,delivered,arrivals = z["stats"],z["delivered"],z["arrivals"]
        archive.check_ports(r,stats,delivered,arrivals,STEP,1000,2000)
        e0,f0 = port_differences(hits,arrivals[0],"arrivals")
        e1,f1 = port_differences(alpha,delivered[0,:,:,1:3],"delivered")
        return max(e0,e1),f0+f1


def one_trial(src,key,r,path,drive,bits,graph,groups,edges,paths,params,fp_hash,commands,detached,old_rows):
    with np.load(path,allow_pickle=False) as z:
        ev = z["events"]
    check_trial(r,paths,fp_hash,commands,bits)
    pathaudit.verify_events(r,ev,graph,groups)
    ids = signatures(ev,groups,detached if bits[1]=="0" else None)
    meta = dict(drive=drive,bits=bits,key=key,old=bits in ANCHORS)
    obs = pathaudit.port_outputs()
    v = []
    for hist in pathaudit.prepare(ev,groups,edges,paths,r,params):
        for a,b in SPANS:
            row = pathaudit.coverage(hist,STEP,a,b,obs if a==10000 else None)
            if bits in ANCHORS:
                old = old_rows[key,a,b,row["pid"]]
                require(all(old[k]==str(vv) for k,vv in row.items() if vv is not None)
                        and all(not old[k] for k,vv in row.items() if vv is None),"historical allocation mismatch")
            v.append(dict(**meta,start_ms=a*STEP,stop_ms=b*STEP,**row))
    ref_type = "legacy_raster_only"
    deviation = None
    failed = []
    if bits not in ANCHORS:
        deviation,failed = observations(path,r,ev,*obs)
        ref_type = "new_observer"
    elif bits in ("1111","0111"):
        p = BRIDGE/(drive+"_"+bits)
        observed = json.loads((p/"record.json").read_bytes())
        check_trial(observed,paths,fp_hash,commands,bits)
        require(observed["spike_sha256"]==r["spike_sha256"] and
                observed["graph"]["effective_synapses_sha256"]==r["graph"]["effective_synapses_sha256"]
                and observed["command_clock"]["expanded_sha256"]==commands[1] and
                observed["terminal_window_ms"]==[1000.,2000.] and
                observed["numerics"]["membrane_solver"]=="euler","ineligible active bridge")
        pathaudit.verify_events(observed,ev,graph,groups)
        deviation,failed = observations(p/"ports.npz",observed,ev,*obs)
        ref_type = "new_port_observer_on_old_raster"
    check = dict(**meta,n_events=len(ev),spike_sha256=r["spike_sha256"],commands=commands[0],
                 expanded_commands=commands[1] if deviation is not None else None,
                 cell_sha256=fp_hash,synapse_sha256=r["graph"]["effective_synapses_sha256"],
                 reference=ref_type,max_scaled_error=deviation,
                 passive_granule_exact=bits[1]=="0" or None,
                 strict_port_ok=not failed if deviation is not None else None,
                 failed_values=len(failed) if deviation is not None else None)
    return (ids,check,v,{span:score_window(ev,2576,*span,STEP) for span in SPANS},
            [dict(**meta,**row) for row in failed])


def audit(out,src,digest):
    audited = {str(k.relative_to(RESEARCH)):archive.verify_inputs(k,v) for k,v in HASHES.items()}
    audited[src.name] = archive.verify_inputs(src,digest)
    require(json.loads((src/"receipt.json").read_bytes())["all_computed"] and
            json.loads((BRIDGE/"receipt.json").read_bytes())["all_events_matched"],"prior stage incomplete")
    with (OLD_PATHS/"paths.csv").open() as f:
        old = {(r["case"],round(float(r["start_ms"])/STEP),round(float(r["stop_ms"])/STEP),int(r["pid"])):r
               for r in csv.DictReader(f) if r["tag"]=="lat" and float(r["duration_ms"])==2000}
    graph,groups,_,edges,paths = archive.read_graph()
    require([paths[p]["name"] for pair in TAGS for p in pair]==["mossy_fibers_to_purkinje",
        "MF_to_Granule","Granule_to_PC","Basket_to_PC","Stellate_to_PC"],"switch assignment")
    params = pathaudit.parameters()
    with np.load(INPUT/"backend.npz",allow_pickle=False) as initial:
        fp = initial["fp"]
    fp_hash = sha256(fp.astype("<f8").tobytes()).hexdigest()
    granule = groups["Granule_L"]
    ref,first,cycle = detached_granule(fp,granule)
    npz(out/"autonomous.npz",events=ref,gids=granule,first_tick=first,isi_ticks=cycle)
    write_table(out/"autonomous.csv",[dict(gid=int(i),first_tick=int(t),isi_ticks=int(d),
                first_ms=t*STEP,period_ms=d*STEP,initial_mV=fp[i,10],bias_pA=fp[i,6]) for
                i,t,d in zip(granule,first,cycle)])
    all_cells,packets,checks,paths_out,control = {},{},{},[],[]
    failures = []
    for drive in DRIVES:
        commands = input_bytes(drive)
        for bits in CELLS:
            key,r,path = locate(src,drive,bits)
            sig,check,v,scores,errors = one_trial(src,key,r,path,drive,bits,graph,groups,edges,paths,
                                           params,fp_hash,commands,ref,old)
            failures.extend(errors)
            all_cells[drive,bits] = sig
            packets[drive,bits] = scores
            checks[drive,bits] = check
            paths_out.extend(v)
            print(key,len(v),check["max_scaled_error"],flush=True)
    write_table(out/"checks.csv",list(checks.values()))
    save(out/"port_failures.json",failures)
    write_table(out/"paths.csv",paths_out)
    good = verify_bridge(all_cells,control)
    write_table(out/"controls.csv",control)
    require(good,"version comparison blocked")
    summary,contrasts = [],[]
    for drive in DRIVES:
        for span in SPANS:
            chosen = {b:packets[drive,b][span] for b in CELLS}
            summarize(chosen,groups,drive,span,summary,contrasts)
            npz(out/f"{drive}_{span[0]}_{span[1]}.npz",bits=np.asarray(CELLS),
                **{k:np.stack([chosen[b][k] for b in CELLS]) for k in chosen["1111"]})
    write_table(out/"populations.csv",summary)
    write_table(out/"contrasts.csv",contrasts)
    main = [r for r in contrasts if r["start_ms"]==1000. and
            ((r["positive"]=="1111" and r["negative"] in TERMS) or r["pattern"] in ("**11","11**"))
            and r["metric"] in ("firing_rate_hz","spikes")]
    require(len(main)==2*2*2*7 and len(summary)==22*32*3 and len(contrasts)==2*3*2*66*14,
            "incomplete factorial table")
    write_table(out/"primary.csv",main)
    covered = [r for r in checks.values() if r["strict_port_ok"] is not None]
    require(len(covered)==28,"unexpected number of observed cases")
    verify = dict(context(__file__,HERE/"mf_protocol.md",HERE/"bridge_protocol.md",
                  HERE/"tail_protocol.md",tables.__file__,
                  archive.__file__,pathaudit.__file__,archive.ARCHIVE,
                  *(p/"sha256.json" for p in [*HASHES,src])),checked_file_counts=audited,
        controls=len(control),new_conditions=24,reused_conditions=8,active_bridge_cases=4,
        simulations_executed=0,complete_conditions=len(checks),checked_port_archives=len(covered),
        matched_port_archives=sum(r["strict_port_ok"] for r in covered),port_failure_count=len(failures),
        strict_port_checks_passed=not failures,spike_controls_passed=good,
        reconstructed_from_raster_only=4,passive_granule_spikes_per_B0_run=len(ref),
        passive_granule_gids=len(granule),B0_runs=16,paths_by_window=len(paths_out),
        max_scaled_error=max(r["max_scaled_error"] for r in checks.values() if not r["bits"] in ("1100","0100")),
        population_rows=len(summary),contrast_rows=len(contrasts),primary_rows=len(main),
        checks_passed=good and not failures,all_seeds_validated=False,trajectory_convergence_verified=False,
        mechanistic_identification=False,spontaneous_animal_prediction=False)
    save(out/"receipt.json",verify)
    index(out)
    print("passive",len(ref),len(control),"max error",verify["max_scaled_error"])
    for r in main:
        if r["metric"]=="firing_rate_hz":
            print(r["drive"],r["population"],r["term"],r["pattern"],r["value"])
    return verify


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    receipt = audit(fresh(args.output),args.source,args.sha256)
    if not receipt["checks_passed"]:
        raise SystemExit(f"Strict port audit failed for {receipt['port_failure_count']} values")
