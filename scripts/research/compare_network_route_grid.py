"""Align primary and independent tables of the 18 archived delayed cases."""
import argparse
import csv
from pathlib import Path
import tarfile

from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_rescore import verify_inputs
from scripts.research.network_spike_support import require

BASE = RESEARCH/"cycle_13"
PEER = BASE/"route_grid_peer"
PRIMARY = BASE/"route_grid_check_01"


def read(root, stem):
    with (root/(stem+".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main(out):
    verify_inputs(PRIMARY, "7db96fb7951e581dcfff19517f3f787a2d8bc2dacd7e689da16f510533d14ac9")
    package = PEER/"grid_2a09e078.tar.gz"
    require(hash_file(package) == "7866d26a8b3b81a55ed865f05822e2b04b1f3cbe3d7edc550d875a824e9634b3",
            "unexpected review package")
    with tarfile.open(package) as arc:
        for path in (PEER/"results").glob("*"):
            require(arc.extractfile("results/"+path.name).read() == path.read_bytes(), "peer table")
    root = PEER/"results"
    src = {x["tag"]:x for x in read(root,"sources")}
    unit = {(x["tag"],x["window"],x["population"]):x for x in read(root,"all_populations")}
    flow = {(x["tag"],x["window"]):x for x in read(root,"arm_windows")}
    pair = {(x["cell"],x["pair"],x["window"],x["scope"]):x for x in read(root,"paired")}
    require((len(src),len(unit),len(flow)) == (18,792,36), "peer grid size")
    def cell(x):
        return x["solver"]+"_"+x["step_us"].zfill(3)
    def tag(x):
        return cell(x)+"_"+x["arm"]
    w = {"full":"full", "suffix":"tail"}
    def identical(x, y, keys):
        for a,b in keys.items():
            require(x[a] == y[b], f"{tag(x)} {a} {x[a]} != {y[b]}")
    for r in read(PRIMARY,"sources"):
        identical(r,src.pop(tag(r)),dict(events="events2180",spike_sha256="hash2180",
                     pre_spikes="events2020",pre_sha256="hash2020"))
    for r in read(PRIMARY,"populations"):
        if r["population"] != "total":
            identical(r,unit.pop((tag(r),w[r["window"]],r["population"])),
                      dict(cells="total",eligible="ge3",spikes="spikes",active="active"))
    for r in read(PRIMARY,"projection"):
        identical(r,flow.pop((tag(r),w[r["window"]])),dict(source_spikes="lat", VL_spikes="vl",
                  generated="generated",start_pending="inflow",pending="pending",arrived="arrived",
                  at_start="arrive_at_start"))
    diffs = []
    for r in read(PRIMARY,"paired"):
        if r["population"] != "Lat_E_L":
            continue
        for a, b in (("pair","window"),("fixed","both"),("across","fixed6")):
            t = pair.pop((cell(r),r["arm"]+"-sham",w[r["window"]],b))
            identical(r,t,{a+"_n":"n", a+"_sha256":"gid_hash"})
            for metric, key in (("isi_cv","cv_diff"),("cv2","cv2_diff")):
                diffs.append(abs(float(t[key])-float(r[a+"_"+metric])))
    require(not (unit or src or flow) and len(diffs)==144 and max(diffs) <= 1e-12, "readout difference")
    status = dict(source_histories=18, population_windows=792, flow_windows=36, paired_support_sets=72,
                  readouts=len(diffs), max_abs_diff=max(diffs), ancillary_peer_pairs_separate=len(pair),
                  primary_comparisons_matched=True, new_experiments=0, new_simulations=0)
    save(out/"receipt.json",{**context(__file__, PRIMARY/"sha256.json", PEER/"SHA256SUMS"),**status})
    index(out)
    print(status)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    main(fresh(parser.parse_args().output))
