"""Synthetic role probes, with independently generated legacy ledgers. No network run."""
from __future__ import annotations
from dataclasses import replace, asdict
from hashlib import sha256
from pathlib import Path
import csv,io,json,sys,statistics
ROOT=Path(__file__).resolve().parent
mode,run_name=sys.argv[1:]
assert mode in ("create_legacy","check_current")
assert Path(run_name).name==run_name and run_name not in (".","..")
OUT=ROOT/run_name
is_legacy=mode=="create_legacy"
if is_legacy:
    OUT.mkdir(exist_ok=False)
source=ROOT/("legacy" if is_legacy else "tree")/"src"
sys.path.insert(0,str(source))
from dn_sca_tus.full_network import conditional as c, cohort as h, measurements as m, clamp, file_access
from dn_sca_tus.full_network.custody import Custody
assert Path(c.__file__).resolve().is_relative_to(source)
negative={}
# The following fixtures match the first review, first script lines 20-116 and 141-142.
def digest(value):
    return sha256(value.encode() if isinstance(value,str) else value).hexdigest()
def table(header, entries):
    stream=io.StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=header)
    writer.writeheader()
    writer.writerows(entries)
    return stream.getvalue().encode()
def write(path, content):
    path.write_bytes(content)
    return path
def doc(path,x):
    return write(path, json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True).encode()+b"\n")
def refuse(key, fn, snippet=None):
    try:
        fn()
    except ValueError as exc:
        assert not snippet or snippet in str(exc), (key,str(exc),snippet)
        negative[key]=str(exc)
    else:
        raise AssertionError("expected refusal "+key)
def animal(name,split,condition,label):
    return dict(animal_id=name,litter_id="lit-"+name,batch_id="batch",split=split,condition=condition,
                aliases_json="[]",evidence_label=label)
def meta(sample,owner,unit,label):
    return dict(sample_id=sample,animal_id=owner,unit_id=unit,identity_status="confirmed",
                preparation="terminal_slice",evidence_label=label)
def registry(base, people, entries, label):
    write(base/"animals.csv",table(m.ANIMAL_HEADER,people))
    write(base/"samples.csv",table(m.SAMPLE_HEADER,entries))
    return m.load_registry(base/"animals.csv",base/"samples.csv",evidence_label=label)
def study(name, truth=(3,), features=(80,), label="synthetic", channel="passive", paired=False,
          count=10, feature_key=None, owner_condition="D_TUS", original_payload=False):
    base=OUT/name
    base.mkdir()
    assert len(truth)==len(features)
    people=[]; entries=[]; f={}; y={}; splits={}
    artifacts={k:write(base/k, data) for k,data in {
        "code_sha256":b"synthetic inert artifact. no model is run",
        "model_sha256":b"synthetic model description",
        "parameters_sha256":b"synthetic parameters",
        "preprocessing_sha256":clamp.summary_preprocessing_bytes(),
    }.items()}
    chosen = feature_key or ("input_resistance" if channel=="passive" else "event_rate")
    ch=c.Channel(channel,(chosen,),1000 if channel=="passive" else 10,
                 None if channel=="passive" else -65,sampling_rate_hz=1000)
    for i,(n,x) in enumerate(zip(truth,features)):
        split="held_out" if i==0 or not paired else "final_confirmatory"
        owner=f"SIM-{i}"
        people.append(animal(owner,split,owner_condition,label))
        fs,ys=f"feature-{i}",f"spikes-{i}"
        common=dict(split=split,condition=owner_condition,nucleus="Lat",laterality="left",
                    cell_class="glutamatergic",temperature_C=34)
        for sid,unit,modality,component in [(fs,"cell-F",ch.pair[0],ch.pair[1] or ""),(ys,"cell-Y","spontaneous","")]:
            identity=meta(sid,owner,unit,label)
            original=("fictional acquisition "+sid).encode()
            if original_payload and sid==ys:
                write(base/("original-"+ys+".txt"),original)
            provenance=digest(original)
            fixed=dict(**identity,**common,original_sha256=provenance)
            if sid==fs:
                passive=channel=="passive"
                row=dict(**fixed,recording_mode="current_clamp" if passive else "voltage_clamp",
                        component=component,holding_mV="" if passive else -65,duration_ms=ch.duration_ms,
                        sampling_rate_hz=ch.sampling_rate_hz,event_count="" if passive else count,
                        iei_sd="" if passive else "sample",preprocessing_sha256=digest(clamp.summary_preprocessing_bytes()),
                        feature=chosen,unit=ch.units[chosen],value=x)
                payload=table(c.FEATURE_HEADER,[row])
                f[sid]=write(base/(sid+".csv"),payload)
            else:
                times=list(range(20,20*(n+1),20))
                assert len(times)==n and times[-1]<=1000
                row=dict(**fixed,recording_mode="cell_attached",start_ms=0,stop_ms=1000,time_unit="ms",
                        sampling_rate_hz=20000,valid_duration_ms=1000,detector_sha256=digest("synthetic detector"),
                        qc_status="valid",spike_count=n,spike_times_ms_json=json.dumps(times))
                payload=table(m.SPIKE_HEADER,[row])
                y[sid]=write(base/(sid+".csv"),payload)
                splits.setdefault(split,{})[sid]=y[sid]
            entries.append(dict(**identity,modality=modality,component=component,
                                original_sha256=provenance,source_sha256=digest(payload)))
    r=registry(base, people, entries, label)
    shared=dict(ledger=base/"ledger",custody=Custody(base/"custody", "synthetic-fixture"))
    policy=m.SpikePolicy("terminal_slice","Lat","left","glutamatergic","cell_attached",33,35,0,1000,
                         digest("synthetic detector"),20000)
    opts=dict(measurement_policy=policy,channels=(ch,),endpoint_names=("firing_rate_hz",),seed=7,
              uses=(),feature_files=f,outcome_files=y,**{k:digest(v.read_bytes()) for k,v in artifacts.items()})
    if label!="synthetic":
        data=file_access.handoff_bytes(r,feature_files=f,outcome_files=y)
        opts["handoff"]=file_access.SourceHandoff(data,digest(data))
    return base,r,shared,opts,artifacts,splits
def freeze_issue(case):
    base,r,shared,opts,_,_=case
    key=c.freeze_inputs(r,**shared,**opts)
    req=dict(**shared,plan_sha256=key)
    packet=c.issue_inputs(r,**req,files=opts["feature_files"])
    doc(base/"packet.json",packet)
    return req,packet
def predictions(packet, value):
    return {token:dict(firing_rate_hz=value(row)) for token,row in packet["rows"].items()}

def plain(args, split, role=None):
    base,r,shared,opts,_,splits=args
    policy=opts["measurement_policy"]
    kwargs=dict(uses=(),measurement_policy=policy,endpoints=policy.endpoints(("firing_rate_hz",)),
                model_sha256=opts["model_sha256"],preprocessing_sha256=opts["preprocessing_sha256"],
                sealed_files=m.SealedSpikeFiles(opts["outcome_files"]),
                predictions=[h.Prediction(a.animal_id,"firing_rate_hz",0.) for a in r.cohort.animals if a.split==split])
    if role:
        kwargs[role]=r.resolve("spikes-1").source_sha256
    return h.freeze_holdout(r,**shared,split=split,**kwargs)
def build_legacy():
    entries=[]
    for stage in ("issue","submit","unblind","direct"):
        for bad in (False,True):
            name="old_"+stage+("_conflict" if bad else "_control")
            case=study(name,truth=(3,7),features=(80,100),paired=True)
            base,r,shared,opts,arts,splits=case
            row=dict(name=name,stage=stage,conflict=bad)
            if stage=="direct":
                row["tokens"]={s:plain(case,s,"model_sha256" if bad else None) for s in splits}
            else:
                if bad:
                    opts["parameters_sha256"]=r.resolve("spikes-1").source_sha256
                plan=c.freeze_inputs(r,**shared,**opts)
                row["plan"]=plan
                if stage in {"submit","unblind"}:
                    packet=c.issue_inputs(r,**shared,plan_sha256=plan,files=opts["feature_files"])
                    pred=predictions(packet,lambda _:0)
                    if bad:
                        # Build only an envelope for synthetic legacy declarations. Never open an outcome here.
                        response=dict(schema="conditional-response/2",packet_sha256=h._sha(packet),
                                      input_verification=packet["input_verification"],seed=packet["seed"],
                                      artifacts=packet["artifacts"],predictions=pred)
                    else:
                        response=c.prediction_response(packet,pred,artifacts=arts)
                    row["response"]=response
                    if stage=="unblind":
                        row["tokens"]=c.seal_predictions(r,**shared,plan_sha256=plan,response=response)
            assert not any((shared["ledger"]/(s+".opened.json")).exists() for s in splits)
            assert not any((shared["custody"].location/(s+".opened.json")).exists() for s in splits)
            entries.append(row)
    doc(OUT/"old_index.json",entries)
    print("Generated",len(entries),"untouched legacy cases with the 2d1ac473 code; no outcomes disclosed.")
if is_legacy:
    build_legacy()
    sys.exit(0)

res=dict(current_commit="ce8112409475bbaaa57b04b1d21d4ae08442c7f3",legacy_commit="2d1ac473c8cb4654a9c39eecf233f2d10b594cde",
         fixtures="synthetic, including any animal-label fixtures",network_runs=0)
watch={}
events=[]
def count_events(ev,args):
    if ev=="open" and isinstance(args[0],str) and args[0] in watch:
        events.append(watch[args[0]])
sys.addaudithook(count_events)
def guard(files,fn,expected=None):
    watch.clear()
    events.clear()
    watch.update({str(p):p.name for p in files})
    try:
        if expected is None:
            val=fn()
        else:
            try:
                fn()
            except ValueError as exc:
                assert expected in str(exc),(expected,str(exc))
                val=str(exc)
            else:
                raise AssertionError("Expected rejection "+expected)
        assert not events,events
        return val
    finally:
        watch.clear()
def legacy_tests():
    results=[]
    for row in json.loads((OUT/"old_index.json").read_bytes()):
        base=OUT/row["name"]
        r=m.load_registry(base/"animals.csv",base/"samples.csv",evidence_label="synthetic")
        custody=Custody(base/"custody","synthetic-fixture")
        ledger=base/"ledger"
        common=dict(ledger=ledger,custody=custody)
        features={f"feature-{i}":base/f"feature-{i}.csv" for i in range(2)}
        targets={f"spikes-{i}":base/f"spikes-{i}.csv" for i in range(2)}
        files=[*features.values(),*targets.values()]
        if row["stage"]=="issue":
            action=lambda:c.issue_inputs(r,**common,plan_sha256=row["plan"],files=features)
            marker=c.ACCESS
        elif row["stage"]=="submit":
            action=lambda:c.seal_predictions(r,**common,plan_sha256=row["plan"],response=row["response"])
            marker="inputs.submitted.json"
        else:
            action=lambda:h.unblind_holdout(r,**common,split="held_out",freeze_sha256=row["tokens"]["held_out"],
                              outcomes=m.SealedSpikeFiles({"spikes-0":targets["spikes-0"]}))
            marker="held_out.opened.json"
        root=custody.location
        assert not (root/marker).exists()
        state=dict(stage=row["stage"],conflict=row["conflict"])
        if row["conflict"]:
            err=guard(files,action,"holdout payload")
            assert not (root/marker).exists()
            state.update(status="role_conflict_rejected",error=err,protected_opens=0,attempt_marker=False)
        elif row["stage"]=="issue":
            err=guard(files,action,"preprocessing artifact")
            assert (root/c.ACCESS).exists() and (root/"inputs.failed.json").exists() and not (root/c.ISSUED).exists()
            retry=guard(files,action,"already attempted")
            old=json.loads((base/"preprocessing_sha256").read_bytes())["source_files"]
            new=json.loads(clamp.summary_preprocessing_bytes())["source_files"]
            state.update(status="legacy_preprocessing_mismatch_spends_release",error=err,protected_opens=0,
                         attempt_marker=True,failed_marker=True,issued=False,retry=retry,
                         changed_bound_sources=sorted(k for k in old if old[k]!=new[k]))
        elif row["stage"]=="submit":
            val=guard(files,action)
            assert sorted(val)==["final_confirmatory","held_out"] and (root/marker).exists()
            state.update(status="clean_legacy_submission_accepted",protected_opens=0,attempt_marker=True)
        else:
            val=guard([*features.values(),targets["spikes-1"]],action)
            assert (root/marker).exists() and val["registered_holdout_overlap_checked"]
            state.update(status="clean_legacy_open_accepted",unexpected_opens=0,prediction_type=val["prediction_type"],
                         attempt_marker=True)
        results.append(state)
    res["legacy_state_transitions"]=results
legacy_tests()
doc(OUT/"legacy_results.json",res)
print("Legacy results",json.dumps(res["legacy_state_transitions"],indent=2))
def all_sources(case):
    base,r,shared,opts,arts,splits=case
    return [*opts["feature_files"].values(),*opts["outcome_files"].values(),*base.glob("original-*.txt"),*base.glob("train-spikes.csv")]
def role_rechecks():
    rows=[]
    for role in ("code_sha256","model_sha256","parameters_sha256"):
        for field in ("source_sha256","original_sha256"):
            case=study("overlap_"+role+"_"+field,original_payload=True)
            base,r,shared,opts,arts,splits=case
            opts[role]=getattr(r.resolve("spikes-0"),field)
            note=guard(all_sources(case),lambda:c.freeze_inputs(r,**shared,**opts),"holdout payload")
            assert not shared["ledger"].exists() and not shared["custody"].location.exists()
            rows.append(dict(role=role,field=field,target="held_out",stopped_at="freeze_inputs",data_opens=0,ledger_created=False))
    case=study("mock_external_final_overlap",truth=(3,7),features=(80,100),label="animal",paired=True)
    base,r,shared,opts,arts,splits=case
    opts["parameters_sha256"]=r.resolve("spikes-1").source_sha256
    guard(all_sources(case),lambda:c.freeze_inputs(r,**shared,**opts),"holdout payload")
    assert not shared["ledger"].exists() and not shared["custody"].location.exists()
    rows.append(dict(role="parameters_sha256",field="source_sha256",target="final_confirmatory",
           handoff="matching_inventory_supplied",stopped_at="freeze_inputs",data_opens=0,ledger_created=False))
    res["primary_6_plus_1"]=rows
    extra=[]
    for role in ("detector_sha256","preprocessing_sha256","code_sha256","parameters_sha256","model_sha256"):
        case=study("additional_"+role,truth=(3,7),features=(80,100),paired=True)
        base,r,shared,opts,arts,splits=case
        key=r.resolve("feature-1").original_sha256.upper()
        if role=="detector_sha256":
            opts["measurement_policy"]=replace(opts["measurement_policy"],detector_sha256=key)
        else:
            opts[role]=key
        guard(all_sources(case),lambda:c.freeze_inputs(r,**shared,**opts),"holdout payload")
        assert not shared["ledger"].exists()
        extra.append(role)
    res["additional_final_feature_original_rejected"]=extra
    case=study("plain_collision",truth=(3,7),features=(80,100),paired=True)
    for key in ("model_sha256","preprocessing_sha256"):
        guard(all_sources(case),lambda:plain(case,"held_out",key),"holdout payload")
    assert not case[2]["ledger"].exists()
    res["plain_rejected_before_ledger"]=["model_sha256","preprocessing_sha256"]
def labels(scored):
    keys=("prediction_type","feature_roster","row_independence_verified","derived_input_lineage_verified",
          "registered_holdout_overlap_checked","declared_origin","verified_origin","algorithm_execution_verified",
          "biological_validation","animal_confirmatory","input_verification")
    assert scored["prediction_type"]=="conditional_on_joint_anonymous_inputs" and scored["feature_roster"]=="joint_across_registered_splits"
    assert scored["registered_holdout_overlap_checked"] and not any(scored[k] for k in ("row_independence_verified",
             "derived_input_lineage_verified","verified_origin","algorithm_execution_verified","biological_validation","animal_confirmatory"))
    assert all(level=="summary_only" for level in scored["input_verification"].values())
    return {**{k:scored[k] for k in keys}, "source_handoff_mode":scored["source_handoff"]["mode"],
            "independent_origin_verified":scored["source_handoff"]["independent_origin_verified"],
            "mae_hz":scored["endpoints"]["firing_rate_hz"]["mae"]}
def score(case,predictor,*,probe=False,prepared=None):
    base,r,shared,opts,arts,splits=case
    # These are only the four approved algorithm fixtures, never protected study data.
    approved={k:p.read_bytes() for k,p in arts.items()} if prepared is None else prepared
    req,p=guard(opts["outcome_files"].values(),lambda:freeze_issue(case))
    assert not any(v in json.dumps(p) for v in ("SIM-0","D_TUS","held_out","final_confirmatory","cell-F","cell-Y"))
    pred=predictor(p)
    if probe:
        checks=[]
        forbidden=opts["outcome_files"]["spikes-1"]
        for role in c.ALGORITHMS:
            for value in (forbidden,str(forbidden),bytearray(approved[role]),approved[role]+b"#changed"):
                note=guard([*all_sources(case),*arts.values()],
                     lambda:c.prediction_response(p,pred,artifacts={**approved,role:value}),
                     "version differs" if type(value) is bytes else "byte strings")
                checks.append(dict(role=role,value_type=type(value).__name__,file_opens=0,rejection=note))
        guard([*all_sources(case),*arts.values()],lambda:c.prediction_response(p,pred,artifacts=arts),"byte strings")
        res["wrong_artifacts"]=checks
        res["all_path_map_rejected_reads"]=0
    response=guard([*all_sources(case),*arts.values()],lambda:c.prediction_response(p,pred,artifacts=approved))
    doc(base/"response.json",response)
    tokens=guard(all_sources(case),lambda:c.seal_predictions(r,**req,response=response))
    vals={}
    for split,files in splits.items():
        protected=[path for k,path in opts["outcome_files"].items() if k not in files]
        observed=guard(protected,lambda:h.unblind_holdout(r,**shared,split=split,freeze_sha256=tokens[split],
                                                   outcomes=m.SealedSpikeFiles(files)))
        vals[split]=labels(observed)
    return vals
def packet_rechecks():
    case=study("mock_external_clean",truth=(3,7),features=(80,100),label="animal",paired=True)
    base,r,shared,opts,arts,splits=case
    for bad in [None,replace(opts["handoff"],expected_sha256=digest("wrong"))]:
        guard(all_sources(case),lambda:c.freeze_inputs(r,**shared,**{**opts,"handoff":bad}),"source handoff")
    assert not shared["ledger"].exists()
    res["bad_or_missing_handoff_rejected"]=2
    res["mock_external_clean"]=score(case,lambda p:predictions(p,lambda _:0),probe=True)
    case=study("target_coded_summary",truth=(3,7),features=(300,700),channel="EPSC",count=3,feature_key="mean_abs_peak",paired=True)
    scored=score(case,lambda p:predictions(p,lambda x:x["EPSC.mean_abs_peak"]/100))
    assert all(s["mae_hz"]==0 for s in scored.values())
    res["summary_only_known_target_copy"]=scored
    rows=[]
    for x in (80,160):
        case=study("joint_"+str(x),truth=(3,7),features=(80,x),paired=True)
        def pooled(packet):
            yhat=statistics.mean(v["passive.input_resistance"] for v in packet["rows"].values())/20
            rows.append(dict(held_input=80,final_input=x,held_prediction=yhat))
            return predictions(packet,lambda _:yhat)
        scores=score(case,pooled)
        rows[-1].update(held_mae=scores["held_out"]["mae_hz"],tag=scores["held_out"]["prediction_type"],
                           row_independence_verified=scores["held_out"]["row_independence_verified"])
    assert [x["held_prediction"] for x in rows]==[4.,6.]
    res["transductive_control"]=rows
def train_counterexample():
    rows=[]
    for condition in ("D_TUS","D_sham"):
        # A separately registered TRAIN sample. No real animals or held-out results are accessed.
        case=study("registered_train_"+condition,truth=(3,7),features=(80,100),label="animal",paired=True)
        base,r,shared,opts,arts,splits=case
        name="SIM-TRAIN"
        extra=h.Animal(name,"lit-"+name,"train",condition,"batch")
        cohort=h.Cohort((*r.cohort.animals,extra),"animal")
        identity=meta("train-spikes",name,"cell-train","animal")
        row=dict(**identity,split="train",condition=condition,nucleus="Lat",laterality="left",
                 cell_class="glutamatergic",temperature_C=34,recording_mode="cell_attached",start_ms=0,stop_ms=1000,
                 time_unit="ms",sampling_rate_hz=20000,valid_duration_ms=1000,detector_sha256=digest("synthetic detector"),
                 qc_status="valid",spike_count=4,spike_times_ms_json=json.dumps([100,200,300,400]),
                 original_sha256=digest("independent training fixture"))
        data=table(m.SPIKE_HEADER,[row])
        write(base/"train-spikes.csv",data)
        training=h.Sample(**identity,modality="spontaneous",source_sha256=digest(data),original_sha256=row["original_sha256"])
        # Round-trip the expanded roster through the same public CSV importer.
        full_animals=[animal(a.animal_id,a.split,a.condition,"animal") for a in cohort.animals]
        full_samples=[asdict(s) for s in (*r.samples,training)]
        people_path=write(base/"full-animals.csv",table(m.ANIMAL_HEADER,full_animals))
        units_path=write(base/"full-samples.csv",table(m.SAMPLE_HEADER,full_samples))
        reg=m.load_registry(people_path,units_path,evidence_label="animal")
        assert reg.resolve("train-spikes")==training and reg.sha256==cohort.register((*r.samples,training)).sha256
        doc(base/"full_registry.json",dict(cohort=asdict(cohort),samples=[asdict(s) for s in reg.samples]))
        inv=file_access.handoff_bytes(reg,feature_files=opts["feature_files"],outcome_files=opts["outcome_files"])
        opts["handoff"]=file_access.SourceHandoff(inv,digest(inv))
        case=(base,reg,shared,opts,arts,splits)
        declared={**opts,"uses":(h.DevelopmentUse("fit",("train-spikes",)),)}
        if condition=="D_TUS":
            note=guard([*all_sources(case),base/"train-spikes.csv"],lambda:c.freeze_inputs(reg,**shared,**declared),"D_TUS")
            assert not shared["ledger"].exists()
        else:
            assert reg.authorize("fit",["train-spikes"])==(training,)
            note="fit allowed"
        # Only change the recorded functional role. All bytes are generated locally in memory.
        provided={k:p.read_bytes() for k,p in arts.items()}
        provided["parameters_sha256"]=data
        opts["parameters_sha256"]=digest(data)
        assert not opts["uses"]
        scores=score(case,lambda p:predictions(p,lambda _:0),prepared=provided)
        plan=json.loads((shared["custody"].location/c.PLAN).read_bytes())
        assert not plan["uses"] and plan["parameters_sha256"]==training.source_sha256
        rows.append(dict(condition=condition,split="train",fit=note,registered_source_as_parameters=True,
                         outcome_freeze_and_score="accepted",held=scores["held_out"]))
    res["registered_nonholdout_roles"]=rows
role_rechecks()
packet_rechecks()
train_counterexample()
doc(OUT/"results.json",res)
print("Current recheck passed",len(res["primary_6_plus_1"]),"primary cases",len(res["wrong_artifacts"])+1,"artifact controls")
print(json.dumps(res["registered_nonholdout_roles"],indent=2))
