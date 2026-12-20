"""File-open, custody, decimal, duplicate and evidence-level probes. Synthetic only."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, replace
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

from dn_sca_tus.full_network.cohort import unblind_holdout
from dn_sca_tus.full_network.conditional import (
    FEATURE_HEADER, freeze_inputs, issue_inputs, seal_predictions,
)
from dn_sca_tus.full_network.file_access import SourceHandoff, handoff_bytes
from scripts.research import audit_network_clamp as sampled, audit_network_conditional as summary
from scripts.research.audit_network_progression import OpenLog
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save

E=RESEARCH/"cycle_08"
ROLES=("outcome_files","feature_files","clamp_files")
CASES=("decimal","summary","initial_swap","after_swap","stripped","force","same_mouse","between_splits",
       "renamed_pair","flat","unclosed")


def adjust(kind):
    def edit(i,j,raw,rows):
        offset=20
        base=Decimal(("16","16.4","-50","-49.9")[i])
        amp=10 if i<2 else 20
        if kind=="force" and i==j==0:
            base=Decimal(0)
            amp=20
        if kind=="between_splits" and i==2 and j==0:
            base,amp=Decimal(16),10
        if kind=="renamed_pair" and i==1 and j==0:
            base=Decimal(16)
        if kind=="flat" and i in (0,2) and j==0:
            base=Decimal(0)
            amp=0
        high=base+amp*(1 if j else -1)
        def numeric(value):
            return int(value) if i==0 and int(value)==value else float(value)
        points=[numeric(base)]*(offset+1000)
        start=990 if kind=="unclosed" and i==1 and j==0 else 100
        points[offset+start:offset+start+10]=[numeric(high)]*10
        raw.update(current_pA=points,series_before_MOhm=8.1,series_after_MOhm=9.72)
        if j==0:
            raw.update(command_mV=-59.9,junction_mV=.3)
            if kind=="force":
                raw.update(command_mV=-.1,junction_mV=0.,series_before_MOhm=10.,series_after_MOhm=10.)
        for row in rows:
            row.update(event_count=int(bool(amp)),
                       value=dict(event_rate=10 if amp else 0,mean_abs_peak=amp,mean_abs_charge=amp/1000)[row["feature"]])
    return edit


def same_mouse(reg,opts,folder):
    """Create an extra record under a new name without altering the original fixture."""
    old,new="fixture-0-0","replica"
    raw=opts["clamp_files"]
    features=opts["feature_files"]
    payload=json.loads(raw[old].read_bytes())
    ids=dict(sample_id=new,unit_id="other")
    raw[new]=folder/(new+".json")
    save(raw[new],dict(payload,**ids))
    digest=hash_file(raw[new])
    features[new]=folder/(new+".csv")
    with features[old].open() as stream:
        rows=[dict(r,**ids,original_sha256=digest) for r in csv.DictReader(stream)]
    summary.csvfile(features[new],FEATURE_HEADER,rows)
    extra=replace(reg.resolve(old),**ids,source_sha256=hash_file(features[new]),original_sha256=digest)
    save(folder/"extra_registration.json",asdict(extra))
    return reg.cohort.register((*reg.samples,extra))


def case(folder,kind,log):
    folder=fresh(folder/kind)
    if kind=="summary":
        reg,opts,kw,_,artifacts,outcomes=summary.fixture(folder)
    else:
        options=dict(edit=adjust(kind),epsc_holding_mV=-.1 if kind=="force" else -60.2)
        if kind=="flat":
            options.update(features=("event_rate",))
        reg,opts,kw,artifacts,outcomes=sampled.fixture(folder,**options)
    if kind=="same_mouse":
        reg=same_mouse(reg,opts,folder)
    log.paths={str(p.absolute()):role+"/"+s for role in ROLES for s,p in opts.get(role,{}).items()}
    log.calls=[]
    log.phase="inventory"
    inventory=handoff_bytes(reg,**{k:opts[k] for k in ROLES if k in opts})
    with (folder/"source_handoff.json").open("xb") as f:
        f.write(inventory)
    opts["handoff"]=SourceHandoff(inventory,sha256(inventory).hexdigest())
    if kind=="initial_swap":
        paths=opts["outcome_files"]
        a,b="fixture-0-2","fixture-2-2"
        paths[a],paths[b]=paths[b],paths[a]
    if kind=="stripped":
        opts.pop("clamp_rules")
        opts.pop("clamp_files")
        # Even omitting the handoff cannot authorize a summary-only downgrade.
        opts.pop("handoff")
    error=None
    try:
        log.phase="freeze"
        key=freeze_inputs(reg,**opts,**kw)
        if kind=="after_swap":
            opts["feature_files"]["fixture-0-0"]=opts["outcome_files"]["fixture-2-2"]
        log.phase="issue"
        packet=issue_inputs(reg,**kw,plan_sha256=key,files=opts["feature_files"],
                            clamp_files=opts.get("clamp_files"))
        save(folder/"packet.json",packet)
        log.phase="predict"
        response=(summary if kind=="summary" else sampled).execute(packet,artifacts)
        save(folder/"response.json",response)
        log.phase="seal"
        keys=seal_predictions(reg,**kw,plan_sha256=key,response=response)
        for split in ("held_out","final_confirmatory"):
            log.phase=split
            unblind_holdout(reg,**kw,split=split,freeze_sha256=keys[split],outcomes=outcomes[split])
    except ValueError as exc:
        error=str(exc)
    finally:
        phase=log.phase
        log.phase=None
    report=dict(case=kind,stopped_at=phase,error=error,open_events=log.calls)
    save(folder/"execution.json",report)
    print(kind,phase,error,len(log.calls),flush=True)
    return report


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--case",choices=CASES,action="append")
    args=parser.parse_args()
    folder=fresh(args.output.resolve())
    log=OpenLog()
    sys.addaudithook(log)
    chosen=args.case or CASES
    results=[case(folder,k,log) for k in chosen]
    save(folder/"receipt.json",dict(context(__file__,E/"custody_protocol.md",
        *(Path(__file__).with_name(f"audit_network_{n}.py") for n in ("progression","conditional","clamp"))),
        cases=results,seed=20261219,evidence="synthetic",external_custody_verified=False,
        monitoring_scope="Python open audit for the named sample files during inventory through final attempt"))
    index(folder)
    if any((r["error"] is None)!=(r["case"] in ("decimal","summary")) for r in results):
        raise SystemExit("unexpected admission or failure, preserve all records")


if __name__=="__main__":
    main()
