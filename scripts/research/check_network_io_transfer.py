"""Do the already recorded additional histories distinguish the frozen alternate IO pair?"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.research import infer_network_io_sources as model, score_network_io_sources as audit
from scripts.research import network_rescore as archive, network_spike_support as utils
from scripts.research.network_artifacts import context, fresh, index, npz, save
from scripts.research.network_spike_support import require, write_table

BASE = model.HERE
SCORE = BASE/"io_score_01"
LOCKS = {
    SCORE:"0b3339e6f3b6650d2a34b85ed2236175be78d83d2c7dba2bcb8ca8b8ce340234",
    BASE/"io_bridge_01":"1fd3100168ffbeb95519613ff52b3d6865a6debf6fa89da9d818750612c7d1b0",
    BASE/"io_other_01":"d8f94a08f25dc31ce5bc7125573d41cf827f0d1b14009a141f8e79bf0ad9f8b2",
}


def transitions(label,mask,prior,mapping,pair):
    i,j = [q-model.PC for q in pair["pc_gids"]]
    a,b = mapping[i],mapping[j]
    merged = mask&prior
    require(mask[audit.TARGETS,mapping].all() and merged[audit.TARGETS,mapping].all(),
            "missing registered assignment")
    before = prior.sum(axis=1)
    after = merged.sum(axis=1)
    require(np.all(after<=before),"intersection enlarged candidates")
    return dict(group=label,unique_alone=int((mask.sum(axis=1)==1).sum()),
        ambiguous_before=int((before>1).sum()),narrowed=int((after<before).sum()),
        resolved=int(((before>1)&(after==1)).sum()),left_ambiguous=int((after>1).sum()),
        swap_still_matches=bool(merged[i,b] and merged[j,a]),
        remaining_pair_swaps=int(np.triu(audit.alternatives(merged,mapping),1).sum()),
        histogram=model.score(merged)["histogram"])


def run(out):
    for p,d in LOCKS.items():
        archive.verify_inputs(p,d)
    archive.verify_inputs(model.GRAPH,model.LOCKS[model.GRAPH])
    s = json.loads((SCORE/"receipt.json").read_bytes())
    example = s["example"]
    mapping,edges = audit.addresses()
    with np.load(SCORE/"swap_sets.npz",allow_pickle=False) as z:
        prior,primary_swaps = z["accepted"],z["swap_inactive"]
        require(np.array_equal(z["sources"],mapping),"wrong graph")
    require(audit.witness(mapping,edges,primary_swaps)==example and example is not None,
            "primary witness changed")
    outputs,cond,steps,records,first = {},[],[],[],[]
    masks = {}
    for stage in ("bridge","other"):
        lab = BASE/("io_"+stage+"_01")
        v,rows,arrivals = audit.check_data(stage,lab,LOCKS[lab],mapping)
        records.extend(rows)
        require(all(x["accepted_registered"]==x["exact_count_matches"]==model.N_PC for x in rows),
                "conditional assignment missed")
        cond.extend(dict(stage=stage,**d) for d in audit.mask_results(v,mapping))
        for i,row in enumerate(audit.compare_witness(v,arrivals,example)):
            step = rows[i]["state"]
            name = row["case"]
            h = .1 if stage=="bridge" else int(rows[i]["setting"].rsplit("_",1)[1])/1e4
            left = row["first_arrival_difference_tick"]
            first.append(dict(stage=stage,**row,state=step,dt_ms=h,first_difference_ms=left*h if left else None))
            steps.append(transitions(stage+"_"+name,v["candidates"][i,1],prior,mapping,example))
        joint = v["candidates"][:,1].all(axis=0)
        masks[stage] = joint
        for group,select in zip(v["selectors"].tolist(),v["included"],strict=True):
            if group=="all" or group.startswith(("setting_","switch_or_state_")):
                steps.append(transitions(stage+"_"+group,v["candidates"][select,1].all(axis=0),prior,mapping,example))
        w = [x for x in first if x["stage"]==stage]
        changed = [x["first_difference_ms"] for x in w if x["first_difference_ms"] is not None]
        outputs[stage] = dict(cases=len(w),altered_impulse_train=len(changed),
            first_difference_ms_range=[min(changed),max(changed)] if changed else None,
            exposed_within_2s=sum(t<2000 for t in changed),swap_excluded_in_summary=sum(not x["swapped_compatible"] for x in w),
            max_scaled_decimal=max(q["max_scaled_decimal"] for q in rows),
            max_scaled_native=max(q["max_scaled_peak"] for q in rows))
    combined = masks["bridge"]&masks["other"]
    final = combined&prior
    steps.append(transitions("bridge_plus_other",combined,prior,mapping,example))
    write_table(out/"comparison.csv",steps)
    write_table(out/"witness.csv",first)
    write_table(out/"by_method.csv",cond)
    write_table(out/"decimal.csv",records)
    write_table(out/"targets.csv",[dict(pc_gid=i+model.PC,source=mapping[i]+model.IO,
        primary=int(prior[i].sum()),bridge_only=int(masks["bridge"][i].sum()),other_only=int(masks["other"][i].sum()),
        all_conditions=int(final[i].sum())) for i in audit.TARGETS])
    npz(out/"candidates.npz",**masks,after_both=final,sources=mapping)
    save(out/"receipt.json",dict(context(__file__,model.PLAN,model.__file__,audit.__file__,archive.__file__,
        utils.__file__,audit.ADDRESS,audit.MANIFEST,*(p/"sha256.json" for p in LOCKS)),
        registered_contained=True,chosen_on=SCORE.name,example=example,observed_differences=outputs,
        comparison=[a for a in steps if a["group"] in ("bridge_all","other_all","bridge_plus_other")],
        source_trigger="Same recorded source rasters only. No alternative run of the recurrent network.",
        scope="Other histories also change seed, duration and model inputs. No individual-factor inference.",
        simulations_executed=0,unseen_animal_evidence=False))
    index(out)
    for r in steps:
        if r["group"] in ("bridge_all","other_all","bridge_plus_other"):
            print(r)
    print(outputs)


if __name__=="__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--output",required=True,type=Path)
    run(fresh(cmd.parse_args().output))
