"""Re-derive plotted quantities from pinned synthetic archives. No simulation or parameter fitting."""
from __future__ import annotations

import csv
from collections import Counter
from hashlib import sha256
from itertools import combinations, product
import json
from math import fsum, isfinite

import numpy as np

from scripts.research.network_artifacts import RESEARCH, hash_file
from scripts.research.network_rescore import verify_inputs

U = RESEARCH / "cycle_13"
W = RESEARCH / "cycle_12"
Z = RESEARCH / "cycle_10"
V = RESEARCH / "cycle_04"
LOCKS = {
    W/"entry_01": "00b0edf7cf7f814f2c7e22e249f24849402cd3d468a86be1fe00f420e844e786",
    W/"entry_check_01": "106c9a4e80d735483a22f164fb605a4f162658a6b23799b6bd9343fb1ff5c391",
    W/"inventory_01": "344dafc18e501b1f70707c92ce20adae0895f58ca5a8ce3985108c0d15b2de79",
    U/"mf_grid_check_01": "fd3280f4464be066d167ad7b6a6033f8016f59d84d7c49cc272fff043314257c",
    U/"mf_grid_compare_01": "7d45636f3bc30cd22789f59aa7e810da0bda9c006b2e59b2d22c811cc687c951",
    Z/"selection_01": "38b12c1b2303cf4132d8c1d13750a02e66454233ee0b258667077a6ac7673730",
    U/"io_score_01": "0b3339e6f3b6650d2a34b85ed2236175be78d83d2c7dba2bcb8ca8b8ce340234",
    U/"io_transfer_01": "f4fc56fbdc63c70aaf949d5a0787d681b230c8766014a850abf46cd2d4cd0075",
    U/"io_cross_01": "909f40079309518d79d4b2319ba749d38219b11ef1faca5585e128532a09cdc4",
    V/"routes_01": "b19db39808103fe1bbbac6e7ae507c1497965b94a1eaeb596d3b5b52d6911167",
    V/"routes_independent_01": "41d944c6785d710e40bbbf75143b97cee183b65ee4edee5cc145ede151741259",
}
DT = (.1, .05, .025)
GRID = list(product(("euler", "exponential_midpoint"), DT))
SETTINGS = [(20261219, *g) for g in GRID] + [(s, "euler", .1) for s in (20261220, 20261221)]
STATES = ("DD", "UD", "DU", "UU")
MAIN = ("sham", "direct", "sensory", "off_focus")
RANGES = {"PC_L":(1222,1582), "Lat_E_L":(1582,1807), "IO_L":(1956,2068)}
ROUTE_PEER = V/"route_peer/check_03"


def require(ok, what):
    if not ok:
        raise ValueError(what)


def near(actual, expected):
    a, b = float(actual), float(expected)
    require(isfinite(a) and isfinite(b) and abs(a-b) <= 1e-10*max(1.,abs(b)), (a,b))


def unique(rows, key):
    found = {}
    for row in rows:
        n = key(row)
        require(n not in found, f"duplicate evidence key {n}")
        found[n] = row
    return found


def read(path):
    return json.loads(path.read_bytes())


def table(path, delimiter=","):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def pin(*directories):
    for directory in directories:
        verify_inputs(directory, LOCKS[directory])
    return [directory/"sha256.json" for directory in directories]


def emit(folder, filename, rows):
    with (folder/filename).open("x",encoding="utf8",newline="") as f:
        fields = list(rows[0])
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            require(list(r)==fields, "inconsistent derived columns")
            w.writerow(r)


def entry(folder):
    archive, checks, use = W/"entry_01", W/"entry_check_01", W/"inventory_01"
    inputs = pin(archive, checks, use)
    smoke = read(archive/"smoke_receipts.json")
    require(smoke["animal_count"]==0 and smoke["biological_validation"] is False and
            read(checks/"receipt.json")["engineering_checks"] and read(use/"receipt.json")["passed"],
            "entry evidence status")
    totals = unique(table(checks/"checked.csv"), lambda r:r["case"])
    rows = unique(smoke["receipts"], lambda r:r["case"])
    require(len(rows)==18 and set(rows)==set(totals), "entry coverage")
    points, paths, by_case = [], [], []
    for h, stim in product(DT, ("sham","TUS")):
        events = []
        for group in ("H","D"):
            label = f"{group}_{stim}"
            key = f"legacy_drive_{round(h*10000)}_{label}"
            r, ref = rows[key], totals[key]
            require((r["seed"],r["dt_ms"],r["duration_ms"],r["condition"],r["mode"]) ==
                    (20261219,h,20.,label,"MP") and r["graph"]["verified"] and
                    r["behavior"]["incomplete"] and r["behavior"]["valid_steps"]==0 and
                    r["tus_route"]==("sham" if stim=="sham" else "direct_lcn") and
                    (r["disease_profile"], r["disease_status"]) ==
                    (("healthy","healthy_reference") if group=="H" else
                     ("SCA_unspecified","unparameterized_neutral")), key)
            with np.load(archive/(key+".npz"), allow_pickle=False) as z:
                ev = z["events"]
            require(sha256(ev.astype("<i4").tobytes()).hexdigest()==r["spike_sha256"] and
                    ev.shape==(int(ref["n_spikes"]),2) and len(ev)==r["n_spikes"] and
                    ev[:,0].min()>0 and ev[:,0].max()<=round(20/h), key)
            lat = int(((ev[:,1]>=1582)&(ev[:,1]<1807)).sum())
            require(lat==int(ref["n_lat"])==r["population_spike_counts"]["Lat_E_L"], key)
            events.append(ev)
            points.append(dict(case=key,condition=label,dt_ms=h,seed=r["seed"],all=len(ev),lat=lat,
                               profile=r["disease_status"],spike_sha256=r["spike_sha256"]))
        require(np.array_equal(*events), "neutral counterparts differ")
    windows = table(use/"windows.csv")
    for cat, n, stop in (("entry_full",18,20.),("intact_5s",7,5000.)):
        group = [r for r in windows if r["category"]==cat]
        require(len(unique(group, lambda r:r["case"]))==n and all(float(r["start_ms"])==0 and
                float(r["stop_ms"])==stop for r in group),cat)
        fields = ("positive_weight","source_spiking_paths","released_by_stop_paths","active_paths")
        v = {k:int(group[0][k]) for k in fields}
        require(all(int(r[k])==v[k] for r in group for k in fields), "nonconstant path counts")
        used = [int(r["used_edges"]) for r in group]
        paths.append(dict(category=cat,n=n,**v,minimum=min(used),maximum=max(used),total_addresses=70876))
        by_case.extend(group)
    emit(folder,"conditions.csv",points)
    emit(folder,"pathways.csv",paths)
    emit(folder,"address_use.csv",by_case)
    return (points,paths,by_case), inputs


def relay(folder):
    archive, counts = U/"mf_grid_check_01", U/"mf_grid_compare_01"
    inputs = pin(archive, counts)
    peer = U/"mf_grid_peer"
    require(read(counts/"receipt.json")["checks_passed"] and hash_file(peer/"SHA256SUMS") ==
            "d3d230573403f3c726d64da1e9524c18984e2d673499b27a412a6d453601fe0e", "peer check")
    ref = {file.lstrip("./"):h for h,file in (line.split("  ") for line in (peer/"SHA256SUMS").read_text().splitlines())}
    require(hash_file(peer/"by_gid_pc_lat.tsv")==ref["by_gid_pc_lat.tsv"], "peer cells")
    inputs.extend([peer/"SHA256SUMS",peer/"by_gid_pc_lat.tsv"])
    cells = unique((r for r in table(peer/"by_gid_pc_lat.tsv","\t") if r["window"]=="1"),
                   lambda r:(r["setting"],r["pop"],r["bits"],int(r["gid"])))
    effects = unique((r for r in table(archive/"effects.csv") if r["start_ms"]=="1000"),
                     lambda r:(int(r["seed"]),r["solver"],float(r["dt_ms"]),r["population"]))
    signs = unique((r for r in table(counts/"direction.csv") if r["second"]=="1"),
                   lambda r:(r["setting"],r["population"],r["route"]))
    require(len(cells)==18720 and len(effects)==8*22 and len(signs)==8*22*2, "relay coverage")
    result = []
    for j, (seed, solver, dt) in enumerate(SETTINGS):
        setting = f"{seed}_{solver}_{round(dt*10000)}"
        for pop in ("PC_L","Lat_E_L"):
            e = effects[seed,solver,dt,pop]
            gids = range(*RANGES[pop])
            n = len(gids)
            require(e["historical"]==str(j==0) and all(int(e[k])==n for k in ("n","four_n","E_n","I_n")),
                    "support or version")
            for route, on, off in (("E","1110","1010"),("I","1101","1001")):
                pairs = [(cells[setting,pop,on,i],cells[setting,pop,off,i]) for i in gids]
                require(all(int(v["spikes"])>=3 and v["four"]=="1" for pair in pairs for v in pair),
                        "not four-way eligible")
                delta = [int(x["spikes"])-int(y["spikes"]) for x,y in pairs]
                diff = sum(delta)
                count = signs[setting,pop,route]
                up, flat, down = (sum(np.sign(delta)==v) for v in (1,0,-1))
                require([up,flat,down,diff,n]==[int(count[k]) for k in ("up","flat","down","delta","n")]
                        and diff==int(e[route+"_spikes"]) and
                        int(e["E_spikes"])-int(e["I_spikes"])==int(e["E_minus_I_spikes"]), "relay mismatch")
                cv, cv2 = (fsum(float(x[k])-float(y[k]) for x,y in pairs)/n for k in ("cv_sample","cv2"))
                near(cv, e[route+"_four_isi_cv"])
                near(cv2, e[route+"_four_cv2"])
                result.append(dict(order=j,seed=seed,solver=solver,dt_ms=dt,historical=j==0,
                    population=pop,route=route,n=n,spikes=diff,hz_per_cell=diff/n,up=up,flat=flat,
                    down=down,isi_cv=cv,cv2=cv2,E_minus_I=int(e["E_minus_I_spikes"])))
    emit(folder,"relays.csv",result)
    return result, inputs

SUBSETS = ("band3_10", "band11_30", "ge31", "ge3", "ge11")


def support(folder):
    p = Z/"selection_01"
    inputs = pin(p)
    require(read(p/"receipt.json")["complete"], "missing verification")
    lookup = unique((r for r in table(p/"summary.csv") if r["side"]=="entire" and
                    int(r["stop_ms"])==5000 and r["metric"] in ("isi_cv","cv2") and r["subset"] in SUBSETS),
                    lambda r:(r["solver"],float(r["dt_ms"]),r["metric"],r["subset"]))
    require(len(lookup)==60, "interaction coverage")
    with np.load(p/"cells.npz", allow_pickle=False) as z:
        require(list(z["states"])==list(STATES) and list(zip(z["method"],z["dt_ms"]))==GRID and
                list(z["stop_ms"])==[5000,2400] and list(z["metrics"])==["isi_cv","cv2","firing_rate_hz"]
                and list(z["gid"])==list(range(1582,1807)), "selection axes")
        counts, metrics = z["spike_counts"][:,:,:,0], z["per_cell"]
    require(counts.shape==(6,4,225) and metrics.shape==(6,225,4,3), "unexpected cell array")
    minimum = counts.min(axis=(0,1))
    groups = [(minimum>=3)&(minimum<=10), (minimum>=11)&(minimum<=30),
              minimum>=31, minimum>=3, minimum>=11]
    require(np.all(np.sum(groups[:3],axis=0)==groups[3]), "incomplete partition")
    require(np.all(np.isfinite(metrics[:,:,:,:2])==(counts.transpose(0,2,1)>=3)[:,:,:,None]),
            "missing metrics versus spike threshold")
    membership = [dict(gid=1582+i,minimum_spikes=int(n),stratum=next(
        (name for name,mask in zip(SUBSETS[:3],groups[:3]) if mask[i]),"below3")) for i,n in enumerate(minimum)]
    result = []
    for j, (solver,h) in enumerate(GRID):
        for q,metric in enumerate(("isi_cv","cv2")):
            effects = []
            for subset,mask in zip(SUBSETS,groups):
                r = lookup[solver,h,metric,subset]
                n = int(mask.sum())
                require(int(r["n"])==n==int(r["n_finite"])>0, "changed denominator")
                part = metrics[j,mask,:,q]
                means = [fsum(col)/n for col in part.T]
                for k,value in zip(STATES,means):
                    near(value, r[k])
                interaction = fsum(uu-ud-du+dd for dd,ud,du,uu in part)/n
                near(interaction, r["interaction"])
                near(interaction,means[3]-means[1]-means[2]+means[0])
                require(np.sign(interaction)==np.sign(float(r["interaction"])), "interaction sign")
                if subset in ("ge3","ge11"):
                    start = int(subset=="ge11")
                    near(fsum(effects[start:3])/n,interaction)
                effects.append(n*interaction)
                result.append(dict(grid=j,solver=solver,dt_ms=h,metric=metric,subset=subset,n=n,
                                   **dict(zip(STATES,means)),interaction=interaction))
    emit(folder,"support.csv",membership)
    emit(folder,"interactions.csv",result)
    return (result,Counter(r["stratum"] for r in membership)),inputs


def io_sources(folder):
    score, more, cross = U/"io_score_01", U/"io_transfer_01", U/"io_cross_01"
    inputs = pin(score,more,cross)
    receipt = read(cross/"receipt.json")
    require(read(score/"receipt.json")["known_contained"] and read(more/"receipt.json")["registered_contained"],
            "unresolved source omission")
    before, after = [unique(table(p/"targets.csv"), lambda r:int(r["pc_gid"])) for p in (score,more)]
    sources = unique(table(score/"sources.csv"), lambda r:int(r["io_gid"]))
    require(set(before)==set(after)==set(range(1222,1582)) and set(sources)==set(range(1956,2068)),
            "target identity")
    data, classes = [], Counter()
    with np.load(score/"swap_sets.npz",allow_pickle=False) as first, np.load(
            more/"candidates.npz",allow_pickle=False) as extra:
        initial, combined, allowed, owners = (first["accepted"],extra["after_both"],
                                               first["swap_full_history"],first["sources"])
        require(np.array_equal(owners,extra["sources"]) and np.array_equal(
                combined,initial & extra["bridge"] & extra["other"]) and
                np.array_equal(allowed,first["swap_inactive"]) and not np.any(allowed.diagonal()),
                "changed candidate masks")
    for i in range(360):
        gid = 1222+i
        src = int(owners[i])
        a,b = before[gid],after[gid]
        counts = int(a["counts_only"])
        single, union = int(initial[i].sum()),int(combined[i].sum())
        require(1956+src==int(a["source"])==int(b["source"]) and combined[i,src] and
                int(a["accepted_candidates"])==single==int(b["primary"])<=counts and
                int(b["all_conditions"])==union, "candidate counts or inclusion")
        data.append(dict(pc_gid=gid,io_gid=1956+src,counts_only=counts,plus_peak=single,combined=union))
    for i,j in combinations(range(360),2):
        a,b = (sources[int(owners[k])+1956] for k in (i,j))
        quiet = all(s["no_full_train_release"]=="True" for s in (a,b))
        require(allowed[i,j]==allowed[j,i]==(quiet and owners[i]!=owners[j]), "exchange mismatch")
        if owners[i]==owners[j]:
            label = "same_source_no_change"
        elif quiet:
            fired = sum(int(s["max_spikes"])>0 for s in (a,b))
            label = ("both_silent","one_silent","both_spiked")[fired]
        else:
            label = "different_deliveries"
        classes[label]+=1
    require(classes==receipt["classes"] and sum(classes.values())==receipt["paired_rows"]==64620,
            "misclassified pair")
    require(np.argwhere(allowed)[0].tolist()==[0,2] and owners[[0,2]].tolist()==[11,69],
            "witness changed")
    windows = unique(table(cross/"windows.csv"),lambda r:(r["stage"],r["case"]))
    reference = unique(table(more/"witness.csv"),lambda r:(r["stage"],r["case"]))
    require(len(windows)==52 and len(reference)==28 and
            sum(2*int(r["full"]) for r in windows.values())==receipt["changed_target_ticks"]==480,
            "witness coverage")
    timing = []
    for (stage,name),r in windows.items():
        if stage!="other":
            require(not r["first_ms"] and int(r["full"])==0 and stage in ("switch","bridge"), name)
            continue
        ref = reference[stage,name]
        h = float(r["dt_ms"])
        t = round(h*int(ref["first_arrival_difference_tick"]),6)
        near(t, r["first_ms"])
        near(t, ref["first_difference_ms"])
        require(t<2000 and int(r["before_2s"])>0 and int(r["full"])==int(ref["unequal_arrival_ticks"]), name)
        method = name.rsplit("_",2)[0]
        timing.append(dict(case=name,grid=GRID.index((method,h)),solver=method,dt_ms=h,
                           state=ref["state"],first_ms=t))
    require(set(unique(timing,lambda r:(r["grid"],r["state"])))==set(product(range(6),STATES)), "grid gap")
    emit(folder,"candidates.csv",data)
    emit(folder,"classes.csv",[dict(category=k,pc_pairs=v) for k,v in sorted(classes.items())])
    emit(folder,"first.csv",timing)
    return (data,classes,timing),inputs

CONTROL_PAIRS = (("direct","same_product"),("direct","carrier_only"),("sham","zero_pressure"),
                 ("sham","zero_gain"),("sensory_io","off_focus_io"))


def local_cv(ev):
    output = {}
    ids, inverse = np.unique(ev[:,1], return_inverse=True)
    for j,gid in enumerate(ids):
        t = ev[inverse==j,0]
        if len(t)>=3:
            isi = np.diff(t).astype(float)
            require(isi.min()>0,"unordered spike train")
            output[int(gid)] = float(isi.std(ddof=1)/isi.mean())
    return output


def routes(folder):
    archive, check = V/"routes_01",V/"routes_independent_01"
    inputs = pin(archive,check)
    for name, expected in (("main_pair_cv.csv","4c80bb40b79f1afa2806f1fa2a8e29730ac5facd82c89491c02c2637cc45591f"),
                           ("receipt.json","d2d94bdb63fc52a9ebc11ab8922d597c982f79688a58d64817ceacdbb4bc9c8b")):
        require(hash_file(ROUTE_PEER/name)==expected, "route source changed")
        inputs.append(ROUTE_PEER/name)
    ref, peer = read(check/"receipt.json"),read(ROUTE_PEER/"receipt.json")
    require(ref["engineering_checks"] and peer["engineering_checks"] and peer["cv_flip_min_abs"]==1e-10,
            "route checks missing")
    def make_key(r):
        return int(r["seed"]),r["left"],r["right"],int(r["start"]),r["population"]
    base = unique(table(archive/"pairs.csv"), make_key)
    roster = unique(table(ROUTE_PEER/"main_pair_cv.csv"),make_key)
    require(len(base)==10350 and len(roster)==1380, "pair table length")
    results, equivalence = [], []
    for seed in range(20261219,20261224):
        meta = read(archive/f"s{seed}.json")
        with np.load(archive/f"s{seed}.npz", allow_pickle=False) as z:
            rasters = {k:z[k] for k in z}
        for l,r in CONTROL_PAIRS:
            same = np.array_equal(rasters[l],rasters[r]) and meta[l]["terminal_dose"]==meta[r]["terminal_dose"]
            require(same, "nonidentical route control")
            equivalence.append(dict(seed=seed,left=l,right=r,identical=same))
        for start,(pop,(first,last)) in product((2000,2500),RANGES.items()):
            stop = start+500
            by_route = {}
            for route in MAIN:
                z = rasters[route]
                subset = z[(z[:,0]>start*10)&(z[:,0]<=stop*10)&(z[:,1]>=first)&(z[:,1]<last)]
                by_route[route] = subset,local_cv(subset)
            for l,r in combinations(MAIN,2):
                key = (seed,l,r,start,pop)
                a,b = base[key],roster[key]
                require(all(a[k]==b[k] for k in a if k!="delta_cv") and int(a["stop"])==stop,
                        "pair source mismatch")
                require(bool(a["delta_cv"])==bool(b["delta_cv"]), "missingness differs")
                if a["delta_cv"]:
                    near(a["delta_cv"],b["delta_cv"])
                (x,u),(y,v) = by_route[l],by_route[r]
                same = np.array_equal(x,y)
                delta = len(y)-len(x)
                both = u.keys() & v.keys()
                identity = sha256(np.array(sorted(both),dtype="<i4").tobytes()).hexdigest()
                require(identity==b["common_gid_sha256"], "different GIDs despite equal counts")
                nl,nr,nc = len(u),len(v),len(both)
                require([int(b[k]) for k in ("same_count","same_window_events","delta_spikes",
                        "n_cv_left","n_cv_right","n_common","n_only_left","n_only_right")] ==
                        [int(delta==0),int(same),delta,nl,nr,nc,nl-nc,nr-nc], "mismatched route measures")
                d = fsum(v.values())/nr-fsum(u.values())/nl if nl and nr else None
                if d is not None:
                    near(d,a["delta_cv"])
                common = fsum(v[k]-u[k] for k in both)/nc if nc else None
                for value,k in ((d,"delta_cv"),(common,"delta_cv_common")):
                    if value is None:
                        require(b[k]=="", "undefined metric filled")
                    else:
                        near(value,b[k])
                flip = (common is not None and min(abs(common),abs(d))>1e-10 and d*common<0)
                require(int(flip)==int(b["sign_flip"]), "flip misclassified")
                results.append(dict(seed=seed,left=l,right=r,start=start,stop=stop,population=pop,
                    delta_spikes=delta,same_events=int(same),same_count_different_events=int(delta==0 and not same),
                    n_left=nl,n_right=nr,n_common=nc,common_gid_sha256=identity,membership_changed=int(max(nl,nr)>nc),
                    delta_cv=d,common_cv=common,flip=int(flip)))
    require(equivalence==ref["predicted_identical"], "missing equivalent control")
    for pop in RANGES:
        group = [r for r in results if r["population"]==pop]
        public = ref["main_route_pairs"][pop]
        previous = peer["main_pair_stats"][pop]["all"]
        require(len(group)==public["total"]==60 and
                sum(r["same_events"] for r in group)==public["events_identical"] and
                sum(r["same_count_different_events"] for r in group)==public["equal_count_different_events"] and
                sum(r["membership_changed"] for r in group)==previous["changed_membership"] and
                sum(r["flip"] for r in group)==previous["cv_sign_flips"], "route subgroup totals")
    emit(folder,"route_pairs.csv",results)
    emit(folder,"equivalent.csv",equivalence)
    emit(folder,"exposure.csv",[dict(route=k,**v) for k,v in peer["scheduled_ex_only"].items()])
    return (results,equivalence),inputs


BUILD = {"entry":entry, "relay":relay, "support":support, "io":io_sources, "routes":routes}
