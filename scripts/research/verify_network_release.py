"""Read historical connection fields and compare actual NEST weights to direct recurrence."""
import argparse
import json
from pathlib import Path
import sys

import nest
import numpy as np

from scripts.research.network_artifacts import ROOT, SOURCE, RESEARCH, context, fresh, hash_file, index, save

LEGACY = ROOT/"healthy_mouse_closed_loop_precise/docs/research/legacy_readback.json"
NATIVE = SOURCE/"backend/neural_parameters.json"
HEADER = Path(sys.prefix)/"include/nest/tsodyks2_synapse.h"
PROTOCOL = RESEARCH/"cycle_03/protocol.md"
TIMES=(10.,15.,65.,165.,665.,1665.)
RECEPTOR={"EX":0,"IN":1,"SLOW":2}


def expected(times,fields):
    # Track unavailable pool after release, not the stored pre-release x.
    used=None
    responses=[]
    for t in times:
        if used is None:
            x=fields["x"]
            u=fields["u"]
        else:
            interval=t-prev
            x=1-used*np.exp(-interval/fields["tau_rec"])
            residual=u*np.exp(-interval/fields["tau_fac"]) if fields["tau_fac"] else 0.
            u=residual+fields["U"]*(1-residual)
        used=1-x+x*u
        responses.append(float(fields["weight"]*x*u))
        prev=t
    return responses


def as_nest_fields(row):
    port,delay,w,U,rec,fac,x=row[3:]
    return dict(receptor=RECEPTOR[port],delay=delay,weight=-w if port=="IN" else w,
                U=U,u=.5,x=x,tau_rec=rec,tau_fac=fac)


def replay(params,offset):
    nest.ResetKernel()
    nest.resolution=.1
    nest.local_num_threads=1
    times=np.asarray(TIMES)+offset
    stim=nest.Create("spike_generator",params={"spike_times":times-.1})
    pre=nest.Create("parrot_neuron")
    nest.Connect(stim,pre,syn_spec={"delay":.1})
    sr=nest.Create("spike_recorder")
    nest.Connect(pre,sr)
    recorder=nest.Create("weight_recorder")
    nest.CopyModel("tsodyks2_synapse","synapse_under_test",{"weight_recorder":recorder})
    targets={}
    for name,values in params.items():
        post=nest.Create("parrot_neuron")
        targets[name]=post.tolist()[0]
        # parrot port 1 discards spikes. This tests the connection, not a neuron model.
        args={k:v for k,v in values.items() if k!="receptor"}
        nest.Connect(pre,post,syn_spec=dict(synapse_model="synapse_under_test",receptor_type=1,**args))
    nest.Simulate(float(times[-1]+10))
    events=recorder.events
    observed=sr.events["times"]
    if not np.allclose(observed,times,rtol=0,atol=1e-12):
        raise ValueError("driver did not emit the registered train")
    rows={}
    for name,target in targets.items():
        select=events["targets"]==target
        weights=events["weights"][select]
        observed_times=events["times"][select]
        ideal=expected(times,params[name])
        matched=weights.shape==times.shape
        gap=float(np.max(np.abs(weights-ideal))) if matched else None
        rows[name]=dict(target=target,times_ms=observed_times.tolist(),nest_weights=weights.tolist(),
                        expected=ideal,max_error=gap,passed=bool(matched and gap<=1e-12 and
                            np.allclose(observed_times,times,atol=1e-12,rtol=0)))
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    folder=fresh(parser.parse_args().output)
    nest.set_verbosity("M_WARNING")
    fields=json.loads(NATIVE.read_text())
    old=json.loads(LEGACY.read_text())
    active={n:as_nest_fields(spec) for n,spec in fields["scaffold_paths"].items() if spec[7]>0}
    report=dict(context(__file__,PROTOCOL,LEGACY),nest=nest.__version__,header=HEADER.name,
        header_sha256=hash_file(HEADER),source_lines=[237,258,265,272],chemical_paths=len(active),
        excluded_gap_path=dict(historical=old["connections"]["io_to_io"],
                               reduced=fields["scaffold_paths"]["olivary_to_olivary_registered"]),
        test_scope="NEST isolated release weights only. No postsynaptic or animal validation.")
    comparisons={}
    for name,values in active.items():
        source=old["connections"][name]
        delta={}
        for key,value in values.items():
            histogram=source[key]
            equal=all(abs(float(v)-value)<=1e-12 for v in histogram) and sum(histogram.values())==source["count"]
            if not equal:
                delta[key]=dict(model=value,readback=histogram)
        comparisons[name]=dict(reduced=values,n=source["count"],different_fields=delta,
                               model=source["synapse_model"],matches=not bool(delta))
    save(folder/"parameter_comparison.json",dict(report,comparisons=comparisons))
    all_runs={str(offset):replay(active,offset) for offset in (0.,100.)}
    stable=all(np.allclose(all_runs["0.0"][n]["nest_weights"],all_runs["100.0"][n]["nest_weights"],
                          rtol=0,atol=1e-12) for n in active)
    passed=all(r["passed"] for table in all_runs.values() for r in table.values()) and stable
    consistent=all(row["matches"] for row in comparisons.values()) and len(active)==19
    save(folder/"release.json",dict(report,runs=all_runs,shift_invariant=stable,
         legacy_parameters_match=consistent,isolated_release_passed=passed))
    index(folder)
    print("different fields",[(k,v["different_fields"]) for k,v in comparisons.items() if not v["matches"]])
    print("release",passed,"history",consistent, "shift",stable)
    return int(not (passed and consistent))


if __name__=="__main__":
    raise SystemExit(main())
