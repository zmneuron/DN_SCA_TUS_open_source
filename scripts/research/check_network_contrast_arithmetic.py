"""Separate cancellation of displayed means, roster changes and exact cell contrasts."""
import argparse
from collections import Counter
import csv
from fractions import Fraction
import gzip
import json
import math
from pathlib import Path

import numpy as np

from network_artifacts import RESEARCH, context, fresh, index, save
from network_rescore import verify_inputs
from network_spike_support import STATES, CONTRASTS, require, write_table, gid_digest

BASE=RESEARCH/"cycle_13"
Z=RESEARCH/"cycle_10"
SUP=BASE/"figures_01/support"
PINS={BASE/"current_01":"440cbdcd68750af0f68413b8513c7708c4f43b7196dd10f552d7a9e102ef9b42",
      SUP:"27dea06213856594703349c934a1397659333bc9824f1877e68419481f669e9b",
      Z/"late_01":"8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3",
      Z/"late_check_02":"ba398a7fd11557825c92c3c32217efd0908c0cac1a56fa68dad02b79b276aa35",
      Z/"selection_01":"38b12c1b2303cf4132d8c1d13750a02e66454233ee0b258667077a6ac7673730",
      Z/"interface_02":"97937251c64f0eabacaa48e0294be7ca82973473098d05371854e0518858f433"}
LEVELS=("3","11","31")
METRICS=("isi_cv","cv2")
FORMS=((1,0),(2,0),(3,0),(3,1,0,2))


def read(path):
    return json.loads(path.read_bytes())


def table(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def scalar(v):
    return None if v in ("",None) else float(v)


def sign(x):
    return None if x is None else int(x>0)-int(x<0)


def exact(values):
    results={}
    for name,ids in zip(CONTRASTS,FORMS,strict=True):
        terms=[values[i] for i in ids]
        results[name]=None if None in terms else float(sum(
            Fraction(v) if i%2==0 else -Fraction(v) for i,v in enumerate(terms)))
    return results


def flags(matrix):
    def reversal(a):
        x=[v for v in a if v is not None]
        return bool(x and min(x)<0<max(x))
    return dict(has_missing=any(None in a for a in matrix),
                includes_exact_zero=any(0 in a for a in matrix),
                threshold_reversal_in_any_setting=any(reversal(a) for a in zip(*matrix)),
                setting_reversal_at_any_threshold=any(reversal(a) for a in matrix))


def archive(effect,source,pop,metric,solver,h,scope,threshold,summary,disagreements):
    totals=summary.setdefault(source,Counter())
    values=[scalar(effect.get("readouts",effect)[k]) for k in STATES]
    out=exact(values)
    totals["rows"]+=1
    for key,ref in out.items():
        old=scalar(effect[key])
        totals["values"]+=1
        if ref is None or old is None:
            totals["unavailable"]+=1
            drift=(ref is None)!=(old is None)
        else:
            totals["finite"]+=1
            totals["binary_delta"]+=int(old!=ref)
            totals["exact_zero"]+=int(ref==0)
            totals["max_abs"]=max(totals["max_abs"],abs(old-ref))
            drift=abs(old-ref)>1.e-10*max(1.,abs(ref))
        if drift or sign(old)!=sign(ref):
            totals["discrepancies"]+=1
            disagreements.append(dict(source=source,population=pop,metric=metric,solver=solver,dt=h,
                                  scope=scope,threshold=threshold,contrast=key,recorded=old,exact=ref,
                                  sign_change=sign(old)!=sign(ref),large_or_missing=drift))
    return out


def cell_readback(joint):
    rows=[]
    plotted=table(SUP/"interactions.csv")
    with np.load(Z/"selection_01/cells.npz",allow_pickle=False) as pack:
        counts=pack["spike_counts"][:,:,:,0].min(axis=(0,1))
        units=pack["gid"]
        x=pack["per_cell"]
        require(list(pack["states"])==list(STATES) and np.array_equal(units,np.arange(1582,1807))
                and list(pack["metrics"][:2])==list(METRICS),"cell axes")
        grid=list(zip(pack["method"].tolist(),pack["dt_ms"].tolist()))
    selections={"ge3":counts>=3,"ge11":counts>=11,"ge31":counts>=31,
                "band3_10":(counts>=3)&(counts<=10),"band11_30":(counts>=11)&(counts<=30)}
    for p in plotted:
        j=int(p["grid"])
        metric=p["metric"]
        method,h=grid[j]
        require(method==p["solver"] and float(p["dt_ms"])==h,"grid")
        sel=selections[p["subset"]]
        n=int(sel.sum())
        require(n==int(p["n"]),"plot denominators")
        exact_means=[sum(map(Fraction.from_float,vector.tolist()))/n
                     for vector in x[j,sel,:,METRICS.index(metric)].T]
        direct=exact(exact_means)
        values=[float(p[k]) for k in STATES]
        base=exact(values)["interaction"]
        chart=float(p["interaction"])
        require(all(abs(v-float(q))<=1e-10 for v,q in zip(values,exact_means)),"plotted state")
        stored=None
        state_error=0.
        joint_diffs=0
        if p["subset"].startswith("ge"):
            block=joint["levels"][p["subset"][2:]]
            require(block["gid_sha256"]==gid_digest(units[sel]),"GID match")
            match,=(q for q in block["settings"] if q["solver"]==method and q["dt_ms"]==h)
            stored=match[metric]["interaction"]
            state_error=max(abs(match[metric][k]-float(v)) for k,v in zip(STATES,exact_means))
            joint_diffs=sum(sign(match[metric][k])!=sign(v) for k,v in direct.items())
        exact_cell=direct["interaction"]
        rows.append(dict(grid=j,solver=method,dt_ms=h,metric=metric,subset=p["subset"],n=n,
             exact_cell=exact_cell,displayed_means_exact=base,plotted=chart,joint=stored,
             chart_abs_error=abs(chart-exact_cell),chart_sign_change=sign(chart)!=sign(exact_cell),
             displayed_sign_change=sign(base)!=sign(exact_cell),joint_state_error=state_error,
             joint_sign_changes=joint_diffs,joint_error=abs(stored-exact_cell) if stored is not None else None))
    require(len(rows)==60 and sum(p["joint"] is not None for p in rows)==36,"cells")
    return rows


def two_unit_counterexample():
    def local(gaps):
        return math.fsum(2*abs(a-b)/(a+b) for a,b in zip(gaps,gaps[1:]))/(len(gaps)-1)
    a,b=local([10,15]*15),local([5,15]*15)
    rows=[]
    for t in LEVELS:
        x,y=(((a+local([5,5]))/2,(b+local([5,30]))/2) if t=="3" else (a,b))
        values=(x,x,y,y)
        contrasts=exact(values)
        require(contrasts["interaction"]==contrasts["delta_input"]==0 and
                contrasts["delta_intrinsic"]==contrasts["delta_total"]!=0,"hand control")
        rows.append(dict(minimum=int(t),DD=x,UD=x,DU=y,UU=y,legacy=y-x-y+x,**contrasts))
    return rows


def main(out):
    counts={f.name:verify_inputs(f,pin) for f,pin in PINS.items()}
    candidate=read(BASE/"current_01/mechanism_exchange_receipt.json")
    joint=read(Z/"interface_02/joint.json")["populations"]
    require(candidate["interval_sensitivity"]==joint["Lat_E_L"] and candidate["all_conditions_sham"],
            "candidate origin")
    summary,flags_diff,controls={},[],[]
    mismatches=[]
    for row in candidate["settings"]:
        with gzip.open(RESEARCH/row["original"]["path"]) as stream:
            original=json.load(stream)
        for pop,metrics in original["decompositions"].items():
            for metric,scopes in metrics.items():
                for scope,effect in scopes.items():
                    archive(effect,"legacy",pop,metric,row["solver"],row["dt_ms"],scope,None,summary,mismatches)
    for row in table(Z/"late_check_02/fixed.csv"):
        archive(row,"fixed",row["population"],row["metric"],row["solver"],row["dt_ms"],
                "across",None,summary,mismatches)
    for pop,item in joint.items():
        for metric in METRICS:
            corrected={name:[] for name in CONTRASTS}
            zeros={kind:[] for kind in ("input_D","input_U","intrinsic_D","intrinsic_U")}
            for threshold in LEVELS:
                block=item["levels"][threshold]["settings"]
                layer={k:[] for k in (*CONTRASTS,*zeros)}
                for record in block:
                    effect=record[metric]
                    updated=archive(effect,"joint",pop,metric,record["solver"],record["dt_ms"],
                                    "all_settings",threshold,summary,mismatches)
                    for k,v in updated.items():
                        layer[k].append(v)
                    a,b,c,d=(effect[k] for k in STATES)
                    for key,p in (("input_D",(a,a,c,c)),("input_U",(b,b,d,d)),
                                  ("intrinsic_D",(a,b,a,b)),("intrinsic_U",(c,d,c,d))):
                        dd,ud,du,uu=p
                        naive=None if None in p else uu-ud-du+dd
                        require(exact(p)["interaction"]==(0 if naive is not None else None),"constructed null")
                        layer[key].append(naive)
                for k in corrected:
                    corrected[k].append(layer[k])
                for k in zeros:
                    zeros[k].append(layer[k])
            for k,a in corrected.items():
                old,new=item["screens"][metric][k],flags(a)
                for field,value in new.items():
                    if old[field]!=value:
                        flags_diff.append(dict(population=pop,metric=metric,key=k,field=field,
                                               previous=old[field],exact=value))
            for k,a in zeros.items():
                vec=[v for row in a for v in row if v is not None]
                controls.append(dict(population=pop,metric=metric,axis_held=k,finite=len(vec),
                        nonzero=sum(v!=0 for v in vec),max_abs=max(map(abs,vec),default=None),**flags(a)))
    figure=cell_readback(joint["Lat_E_L"])
    example=two_unit_counterexample()
    for f,rows in (("disagreements",mismatches),("flag_changes",flags_diff),("constructed_nulls",controls),
                   ("chart",figure),("two_units",example)):
        if rows:
            write_table(out/(f+".csv"),rows)
    display=dict(rows=len(figure),maximum_plotted_error=max(r["chart_abs_error"] for r in figure),
                 maximum_joint_error=max(r["joint_error"] or 0. for r in figure),
                 maximum_joint_state_error=max(r["joint_state_error"] for r in figure),
                 chart_sign_changes=sum(r["chart_sign_change"] for r in figure),
                 displayed_sign_changes=sum(r["displayed_sign_change"] for r in figure),
                 joint_sign_changes=sum(r["joint_sign_changes"] for r in figure))
    statuses=Counter(r["source"] for r in mismatches)
    total=dict(archived=summary,sign_or_value_failures=len(mismatches),affected_tables=statuses,
            joint_flags_changed=len(flags_diff),cell_reference=display,
            constructed_nulls=dict(finite=sum(p["finite"] for p in controls),
                false_nonzero=sum(p["nonzero"] for p in controls),
                false_threshold_reversal=sum(p["threshold_reversal_in_any_setting"] for p in controls),
                false_setting_reversal=sum(p["setting_reversal_at_any_threshold"] for p in controls)),
            hand_control_legacy=[r["legacy"] for r in example],
            data_previously_seen=True,simulations=0,corrected_underlying_source=False,
            general_sign_safety=False,biological_claim=False)
    save(out/"receipt.json",dict(context(__file__,Path(verify_inputs.__code__.co_filename),
             Path(require.__code__.co_filename),BASE/"interaction_review_protocol.md",*(k/"sha256.json" for k in PINS)),
             **total,input_files=counts))
    index(out)
    print(json.dumps(total,indent=2))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--output",required=True,type=Path)
    main(fresh(cli.parse_args().output))
