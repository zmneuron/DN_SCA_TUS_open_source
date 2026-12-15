"""Read only the copied score tables, graph cells and receipts. Python 3 standard library."""
from pathlib import Path
import csv, json, hashlib, sys
from itertools import product
from math import isfinite

assert __debug__
src = Path("input")
out = Path(sys.argv[1])
out.mkdir(exist_ok=False)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def read(p):
    return json.loads((src / p).read_text())
def rows(p):
    with (src / p).open(newline="") as stream:
        return list(csv.DictReader(stream))
def write(name, records):
    with (out / name).open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
def table(path):
    receipt = read(Path(path).parent / "run.json")
    assert receipt["status"] == "completed"
    assert receipt['output_sha256'][path] == sha(src / path)
    return rows(path)
def key(r, col="amplitude_mm"):
    return r['grid'], int(r['seed']), float(r[col])
def point(r, rung="first_rung", latency="latency_ms"):
    return int(r[rung]), float(r["error_mm"]), float(r[latency])
def confirm(a, b):
    assert all(abs(x-y) <= 1e-8 for x,y in zip(a,b)), (a,b)

for manifest in ["registration.sha256","inputs.sha256"]:
    for line in Path(manifest).read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        assert digest == sha(Path(filename)), filename
h = list(product(["base", "fine"], [18041, 18042]))
allkeys = {(*k, a) for k in h for a in [-1.5,0,1.5]}
real = {k for k in allkeys if k[2]}
pos0 = {k for k in allkeys if k[2]>=0}
finepos0 = {k for k in pos0 if k[0]=="fine"}
base = "results/batch/"
intact = table(base+"trials.csv")
assert len(intact)==12
ref={key(r): r for r in intact}
assert set(ref)==allkeys
manifest = read(base+"raw_manifest.json")
assert read(base+"run.json")["output_sha256"][base+"raw_manifest.json"]==sha(src/base/"raw_manifest.json")
assert read("frozen.json")["files"]["native_config.json"]==sha(src/"native_config.json")
graphs={}
native={}
for k,r in ref.items():
    assert r["assigned"]==r["reloaded"]=="True"
    assert int(r["target_rung"])==int(r["td0_rung"])+2
    native[k]=point(r, "td1_rung")
    nr,ne,nt=native[k]
    assert (nr==int(r["target_rung"]))==(r["hit"]=="True")
    confirm([ne,nt],[float(r["td1_paw_x_mm"])-float(r["td1_target_x_mm"]),float(r["td1_t_ms"])-float(r["td0_t_ms"])])
    run=Path(r["raw_folder"])/"run.json"
    assert sha(src/run)==manifest[str(run)]==r["run_sha256"]
    receipt=read(run)
    assert receipt['status']=="completed" and receipt["mode"]=="MP" and receipt["duration_s"]==49
    assert (k[1],k[2])==(receipt["seed"],receipt["amplitude_mm"])
    assert sha(src/"frozen.json") in receipt["sources"].values()
    graph=run.parent.parent / receipt["graph"] / "cells.csv"
    assert sha(src/graph)==manifest[str(graph)]==receipt["graph_sha256"]["cells.csv"]
    assert graphs.setdefault(k[:2],graph)==graph
assert len(graphs)==4
gains=[]
for (g,s),graph in sorted(graphs.items()):
    cells=rows(graph)
    for pop in ["MF_L","SpIN","MN"]:
        gain=[float(r["rhythm_gain_pA"]) for r in cells if r["limb"]=="LF" and r["population"]==pop]
        gains.append(dict(grid=g,seed=s,graph=str(graph),cells_sha=sha(src/graph),population=pop,lf_cells=len(gain),
                          nonzero=sum(x!=0 for x in gain),min_pA=min(gain,default=None),max_pA=max(gain,default=None)))
write("gains.csv",gains)
checks=[]
def add(name,k,alt,paw=None,target_x=None):
    rr,e,t=native[k]
    ar,ae,at=alt
    target=int(ref[k]["target_rung"])
    assert all(isfinite(x) for x in [e,ae,t,at])
    dr=rr==ar
    de,dt=e-ae,t-at
    ep,tp=abs(de)<=1,abs(dt)<=10
    checks.append(dict(control=name,grid=k[0],seed=k[1],amp_mm=k[2],target=target,native_rung=rr,control_rung=ar,
                       native_hit=int(rr==target),control_hit=int(ar==target),same_hit_class=int((rr==target)==(ar==target)),
                       native_error_mm=e,control_error_mm=ae,native_ms=t,control_ms=at,
                       native_minus_control_mm=de,native_minus_control_ms=dt,
                       native_minus_control_paw_x_mm=paw,native_minus_control_target_x_mm=target_x,
                       same_rung=int(dr),within_mm=int(ep),within_ms=int(tp),joint=int(dr and ep and tp)))
for k in sorted(real):
    zero=(*k[:2],0)
    a,b=ref[k],ref[zero]
    assert all(a[n]==b[n] for n in ("prefix_sha256","td0_t_ms","td0_rung","target_rung","td0_paw_x_mm","td0_target_x_mm"))
    dx,dq=[float(a[n])-float(b[n]) for n in ["td1_paw_x_mm","td1_target_x_mm"]]
    confirm([dx-dq],[native[k][1]-native[zero][1]])
    add("copy_sham",k,native[zero],dx,dq)
wheel=table("wheel_motor/record/factorial.csv")
for r in wheel:
    if r["native_mesh"]!="True": continue
    k=key(r,"treatment_mm")
    assert r["target"]==ref[k]["target_rung"] and r["start_rung"]==ref[k]["td0_rung"]
    def arm(prefix):
        return int(r[prefix+"_first_rung"]),float(r[prefix+"_error_mm"]),float(r[prefix+"_td1_ms"])-float(ref[k]["td0_t_ms"])
    confirm(arm("both"),native[k])
    confirm(arm("sham"),native[(*k[:2],0)])
    add("sham_motor",k,arm("wheel"))
for d,name,keys,amp,own,other,lat in [
    ("nominal_target","nominal",allkeys,"amplitude_mm","native","nominal","latency_ms"),
    ("paired_projection","Lat_swap",pos0,"physical_mm","own_donor","other_donor","latency_from_assignment_ms"),
    ("target_phase","phase_swap",finepos0,"physical_mm","own","other","latency_ms")]:
    trial=table(d+"/record/trials.csv")
    assert len(trial)==2*len(keys)
    assert {(key(r,amp),r["arm"]) for r in trial}==set(product(keys,[own,other]))
    for r in trial:
        k=key(r,amp)
        assert r["target"]==ref[k]["target_rung"]
        v=point(r,latency=lat)
        if name in ["Lat_swap","phase_swap"]:
            donor=float(r["donor_mm" if name=="Lat_swap" else "phase_donor_mm"])
            assert donor==(k[2] if r["arm"]==own else 1.5-k[2])
        if r["arm"]==own:
            confirm(v,native[k])
        else:
            add(name,k,v)
summary=[]
def summarize(name,subset):
    fields=["native_hit","control_hit","same_hit_class","same_rung","within_mm","within_ms","joint"]
    summary.append(dict(control=name,n=len(subset),**{f:sum(r[f] for r in subset) for f in fields},
                        all_rungs_equal=all(r["same_rung"] for r in subset),all_joint=all(r["joint"] for r in subset)))
for name,expected in [("copy_sham",real),("sham_motor",real),("nominal",allkeys),("Lat_swap",pos0),("phase_swap",finepos0)]:
    group=[r for r in checks if r["control"]==name]
    assert {(r["grid"],r["seed"],r["amp_mm"]) for r in group}==expected and len(group)==len(expected)
    if name!="nominal": summarize(name,group)
    if name=="copy_sham":
        for col,values in [("grid",["base","fine"]),("amp_mm",[-1.5,1.5])]:
            for value in values:
                summarize(name+"_"+str(value),[r for r in group if r[col]==value])
    if name in ["nominal","Lat_swap","phase_swap"]:
        for motion in [True,False]:
            summarize(name+("_real" if motion else "_sham"),[r for r in group if bool(r["amp_mm"])==motion])
    if name=="Lat_swap":
        summarize("Lat_swap_fine",[r for r in group if r["grid"]=="fine"])
write("pairs.csv",checks)
write("summary.csv",summary)
print((out/"summary.csv").read_text())
print("12 receipts checked, 4 grid/seed references, 5 score tables. No simulation.")
