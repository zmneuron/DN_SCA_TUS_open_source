"""Use exact decimal fractions at the two nearest representable neighbors of each threshold."""
from dataclasses import replace
from fractions import Fraction as Q
import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network.clamp import detect
from scripts.research.audit_network_clamp import make_rule
from scripts.research.network_artifacts import RESEARCH,context,fresh,index,hash_file,save

D=RESEARCH/"cycle_07"/"detection_01"
E=RESEARCH/"cycle_08"


def run(folder):
    folder=fresh(folder)
    rows=[]
    for k in range(-100,101):
        for sign in (-1,1):
            rule=make_rule("IPSC" if sign==1 else "EPSC")
            center=Q(k,10)
            bound=center+sign*10
            for side in (-1,0,1):
                x=float(bound)
                if side:
                    x=math.nextafter(x,math.inf*side)
                target=int((Q(str(x))-center)*sign>=10)
                report=detect([float(center)]*20+[x,x,float(center)],rule,10000.)
                binary_before=int((x-float(center))*sign>=10)
                rows.append(dict(baseline_pA=float(center),sign=sign,sample_pA=x,neighbor=side,
                         fraction_count=target,prior_binary_reconstruction=binary_before,
                         verified_count=report["event_count"]))
    with (folder/"samples.csv").open("x",newline="") as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    for k,v in json.loads((D/"sha256.json").read_text()).items():
        if hash_file(D/k)!=v["sha256"]:
            raise ValueError("detection archive changed")
    grid=[]
    with np.load(D/"traces.npz") as raw:
        for r in csv.DictReader((D/"grid.csv").open()):
            rule=replace(make_rule("IPSC"),threshold_pA=float(r["threshold_pA"]))
            result=detect([0.]*20+raw[r["trace"]].tolist(),rule,int(r["sampling_hz"]))
            error=math.fsum(e["absolute_pC"] for e in result["events"])-float(r["visible_pC"])
            grid.append(dict(source=r["trace"],threshold_pA=r["threshold_pA"],count=result["event_count"],
                             difference_count=result["event_count"]-int(r["count"]),difference_pC=error))
        drift=detect([0.]*20+raw["smooth_drift"].tolist(),make_rule("IPSC"),10000.)
    prior=[r for r in rows if r["fraction_count"]!=r["prior_binary_reconstruction"]]
    errors=sum(r["fraction_count"]!=r["verified_count"] for r in rows)
    ok=errors==0 and len(rows)==1206 and len(grid)==60 and all(
        not r["difference_count"] and abs(r["difference_pC"])<=1e-10 for r in grid)
    save(folder/"receipt.json",dict(context(__file__,E/"decimal_protocol.md",D/"sha256.json",
        Path(__file__).with_name("audit_network_clamp.py")),cases=len(rows),legacy_arithmetic_mismatches=len(prior),
        legacy_missed=sum(r["fraction_count"] for r in prior),new_mismatches=errors,grid=grid,
        drift_false_positives=drift["event_count"],specificity_passed=drift["event_count"]==0,
        engineering_consistency=ok,score_accessed=False))
    index(folder)
    print("checks",len(rows),"legacy arithmetic",len(prior),"current",errors,"controls",len(grid),ok,
          "drift false positive",drift["event_count"])
    return int(not ok)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(p.parse_args().output))
