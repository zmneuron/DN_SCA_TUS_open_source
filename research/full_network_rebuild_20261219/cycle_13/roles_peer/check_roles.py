"""Small, synthetic data-role probes for the fixed commit. No simulation. No real records."""
from __future__ import annotations
from dataclasses import asdict, fields, replace
from hashlib import sha256
from pathlib import Path
import csv, io, json, math, statistics, sys
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"tree"/"src"))
from dn_sca_tus import full_network as net
from dn_sca_tus.full_network import conditional as c, cohort as h, measurements as m, disease as d
from dn_sca_tus.full_network import clamp, exchange_origin, file_access, replay, origin
from dn_sca_tus.full_network.custody import Custody
assert Path(net.__file__).resolve().is_relative_to(ROOT/"tree"/"src")
run_name = sys.argv[1] if len(sys.argv)>1 else "cases"
assert Path(run_name).name == run_name and run_name not in (".","..")
OUT = ROOT/run_name
OUT.mkdir(exist_ok=False)
results = dict(commit="2d1ac473c8cb4654a9c39eecf233f2d10b594cde", fixtures="synthetic only, including mock animal labels", network_runs=0)
negative={}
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
def seal_score(case, req, packet, predictions):
    base,r,shared,opts,artifacts,splits=case
    response=c.prediction_response(packet,predictions,artifacts=artifacts)
    doc(base/"response.json",response)
    keys=c.seal_predictions(r,**req,response=response)
    scores={}
    for split in splits:
        scored=h.unblind_holdout(r,**shared,split=split,freeze_sha256=keys[split],
                                 outcomes=m.SealedSpikeFiles(splits[split]))
        assert not any(scored[k] for k in ("biological_validation","animal_confirmatory",
                   "acoustic_prediction_verified","algorithm_execution_verified","verified_origin"))
        scores[split]=dict(prediction_type=scored["prediction_type"], input_verification=scored["input_verification"],
                          declared_origin=scored["declared_origin"],verified_origin=scored["verified_origin"],
                          source_handoff_mode=scored["source_handoff"]["mode"],
                          independent_origin_verified=scored["source_handoff"]["independent_origin_verified"],
                          detector_quality_verified=scored["measurement"]["detector_quality_verified"],
                          original_verified_by_program=scored["measurement"]["original_verified_by_program"],
                          algorithm_execution_verified=scored["algorithm_execution_verified"],
                          animal_confirmatory=scored["animal_confirmatory"],biological_validation=scored["biological_validation"],
                          required_estimable=scored["progression"]["required_estimable"],
                          scientific_validation=scored["progression"]["scientific_validation"],
                          n=scored["endpoints"]["firing_rate_hz"]["n_registered"],
                          mae=scored["endpoints"]["firing_rate_hz"]["mae"])
    return scores
def predictions(packet, value):
    return {token:dict(firing_rate_hz=value(row)) for token,row in packet["rows"].items()}
def role_tests():
    # Audit synthetic paths through a passive, read-only Python audit hook. No mocks.
    watched = {}; events=[]; phase=["setup"]
    def audit(ev,args):
        if ev=="open" and isinstance(args[0],str) and args[0] in watched:
            path=Path(args[0]); record=watched[str(path)]
            events.append(dict(case=record[0],file=path.name,phase=phase[0],
                disclosure_opened=(record[1]/"held_out.opened.json").exists()))
    sys.addaudithook(audit)
    rows=[]
    for role in ("code_sha256","model_sha256","parameters_sha256"):
        for target in ("source_sha256","original_sha256"):
            name="overlap_"+role+"_"+target
            case=study(name,original_payload=True)
            base,r,shared,opts,arts,_=case
            sample=r.resolve("spikes-0")
            path=(opts["outcome_files"][sample.sample_id] if target=="source_sha256" else base/"original-spikes-0.txt")
            opts[role]=getattr(sample,target)
            arts[role]=path
            watched[str(path)]=(name,shared["ledger"])
            phase[0]="freeze_and_issue"
            req,packet=freeze_issue(case)
            assert not any(e["case"]==name for e in events)
            assert packet["artifacts"][role]==getattr(sample,target)
            phase[0]="predictor_envelope_before_seal"
            response=c.prediction_response(packet,predictions(packet,lambda _:0.),artifacts=arts)
            opened=[e for e in events if e["case"]==name]
            assert len(opened)==1 and not opened[0]["disclosure_opened"]
            phase[0]="seal"
            keys=c.seal_predictions(r,**req,response=response)
            assert not (shared["ledger"]/"held_out.opened.json").exists()
            phase[0]="unblind"
            score=h.unblind_holdout(r,**shared,split="held_out",freeze_sha256=keys["held_out"],
                                    outcomes=m.SealedSpikeFiles(opts["outcome_files"]))
            rows.append(dict(role=role,target=target,declared_uses=opts["uses"],
                             opened_as_artifact_before_reservation=True,mae=score["endpoints"]["firing_rate_hz"]["mae"],
                             prediction_type=score["prediction_type"],algorithm_execution_verified=score["algorithm_execution_verified"],
                             biological_validation=score["biological_validation"]))
    results["direct_role_overlap"]=rows
    # Exercise the stricter external-handoff path separately, with two mock splits.
    case=study("mock_external_final_overlap",truth=(3,7),features=(80,100),label="animal",paired=True)
    base,r,shared,opts,arts,_=case
    path=opts["outcome_files"]["spikes-1"]
    watched[str(path)]=(base.name,shared["ledger"])
    opts["parameters_sha256"]=r.resolve("spikes-1").source_sha256
    arts["parameters_sha256"]=path
    phase[0]="mock_external_freeze_issue"
    req,packet=freeze_issue(case)
    assert not any(e["case"]==base.name for e in events)
    phase[0]="mock_external_predictor_envelope_before_seal"
    response=c.prediction_response(packet,predictions(packet,lambda _:0.),artifacts=arts)
    assert not any((shared["ledger"]/(s+".opened.json")).exists() for s in ("held_out","final_confirmatory"))
    assert [e["phase"] for e in events if e["case"]==base.name]==[phase[0]]
    keys=c.seal_predictions(r,**req,response=response)
    for split in ("held_out","final_confirmatory"):
        phase[0]="mock_external_unblind_"+split
        score=h.unblind_holdout(r,**shared,split=split,freeze_sha256=keys[split],outcomes=m.SealedSpikeFiles(case[-1][split]))
    assert score["source_handoff"]["mode"]=="external_inventory_matched" and not score["source_handoff"]["independent_origin_verified"]
    results["mock_external_final_overlap"]=dict(role="parameters_sha256",split=score["split"],
        source_handoff=score["source_handoff"]["mode"],declared_origin=score["declared_origin"],verified_origin=score["verified_origin"],
        prediction_type=score["prediction_type"],algorithm_execution_verified=score["algorithm_execution_verified"],
        biological_validation=score["biological_validation"],opened_before_either_reservation=True)
    case=study("artifact_mismatch")
    base,r,shared,opts,arts,_=case
    path=opts["outcome_files"]["spikes-0"]
    watched[str(path)]=(base.name,shared["ledger"])
    req,packet=freeze_issue(case)
    phase[0]="predictor_mismatched_artifact"
    refuse("changed_artifact_digest",lambda:c.prediction_response(packet,{},artifacts={**arts,"parameters_sha256":path}),"differs")
    assert any(e["case"]==base.name and e["phase"]==phase[0] and not e["disclosure_opened"] for e in events)
    results["open_log"]=events.copy()
    case=study("nonconditional_overlap")
    base,r,shared,opts,arts,_=case
    policy=opts["measurement_policy"]
    key=h.freeze_holdout(r,**shared,split="held_out",uses=(),measurement_policy=policy,
                 endpoints=policy.endpoints(("firing_rate_hz",)),predictions=[h.Prediction("SIM-0","firing_rate_hz",0)],
                 sealed_files=m.SealedSpikeFiles(opts["outcome_files"]),model_sha256=r.resolve("spikes-0").source_sha256,
                 preprocessing_sha256=opts["preprocessing_sha256"])
    score=h.unblind_holdout(r,**shared,split="held_out",freeze_sha256=key,outcomes=m.SealedSpikeFiles(opts["outcome_files"]))
    results["unconditional_label_when_model_hash_equals_target"]=score["prediction_type"]
def semantic_tests():
    # A controlled target-coded *synthetic* feature. There are no real data and no actual model.
    case=study("coded_summary",truth=(3,7),features=(300,700),channel="EPSC",count=3,feature_key="mean_abs_peak",paired=True)
    req,p=freeze_issue(case)
    assert all("EPSC.mean_abs_peak" in row for row in p["rows"].values())
    scores=seal_score(case,req,p,predictions(p,lambda x:x["EPSC.mean_abs_peak"]/100))
    assert all(v["mae"]==0 for v in scores.values())
    results["known_target_copy_in_summary_only"]=scores
    case=study("simulated_animal_label",truth=(3,),features=(100,),label="animal")
    req,p=freeze_issue(case)
    assert not any(t in json.dumps(p) for t in ["SIM-0","cell-F","cell-Y","held_out","D_TUS"])
    scores=seal_score(case,req,p,predictions(p,lambda _:0))
    assert scores["held_out"]["mae"]==3 and not scores["held_out"]["independent_origin_verified"]
    results["mock_animal_constant_no_execution"]=scores
    rows=[]
    for x in (80,160):
        case=study("transductive_"+str(x),truth=(3,7),features=(80,x),paired=True)
        req,p=freeze_issue(case)
        # Same predictor in both experiments, computed from the anonymous pooled features.
        prediction=statistics.mean(v["passive.input_resistance"] for v in p["rows"].values())/20
        scores=seal_score(case,req,p,predictions(p,lambda _:prediction))
        rows.append(dict(held_feature=80,final_feature=x,held_prediction=prediction,held_mae=scores["held_out"]["mae"]))
    assert [row["held_prediction"] for row in rows]==[4,6]
    results["combined_packet_can_be_transductive"]=rows
    case=study("impossible_iei",channel="EPSC",features=(2.4,),feature_key="iei_cv",count=10)
    req,p=freeze_issue(case)
    n=10
    m_intervals=n-1
    bound=math.sqrt((m_intervals**2*2/(n-2)-m_intervals)/(m_intervals-1))
    cv=next(iter(p["rows"].values()))["EPSC.iei_cv"]
    assert bound<cv<math.sqrt(n-1)
    results["summary_CV_under_one_event_per_slot_assumption"]=dict(slots=10,n=10,exported_cv=cv,upper_bound=bound,
          input_verification=p["input_verification"])
    # Additional explicit negative controls for the same input family.
    case=study("out_of_bound_iei",channel="EPSC",features=(3.0,),feature_key="iei_cv",count=10)
    refuse("coarse_cv_bound",lambda:freeze_issue(case),"CV incompatible")
    case=study("bad_eventcount",channel="EPSC",features=(10,),feature_key="event_rate",count=10)
    refuse("rate_count_mismatch",lambda:freeze_issue(case),"event rate")
    case=study("roster_controls")
    base,r,shared,opts,arts,_=case
    f,y=r.samples
    refuse("same_cell",lambda:c.freeze_inputs(r.cohort.register([replace(f,unit_id="CELL-Y"),y]),**shared,**opts),"independent cells")
    refuse("same_original",lambda:r.cohort.register([replace(f,original_sha256=y.original_sha256),y]),"shared original")
    refuse("spontaneous_as_feature",lambda:c.Channel("passive",("firing_rate_hz",),1000,sampling_rate_hz=1000))
    refuse("holdout_fit",lambda:c.freeze_inputs(r,**shared,**{**opts,"uses":(h.DevelopmentUse("fit",("spikes-0",)),)}),"forbidden")
    refuse("unbound_input_receipt",lambda:h.freeze_holdout(r,**shared,split="held_out",uses=(),
            endpoints=opts["measurement_policy"].endpoints(("firing_rate_hz",)),
            predictions=[h.Prediction("SIM-0","firing_rate_hz",0)],model_sha256=opts["model_sha256"],
            preprocessing_sha256=opts["preprocessing_sha256"],input_receipt_sha256=digest("unbound")),"receipt")
    refuse("bad_preprocessing_hash",lambda:c.freeze_inputs(r,**shared,**{**opts,"preprocessing_sha256":y.source_sha256}),"preprocessing")
    refuse("overlap_feature_target_path",lambda:c.freeze_inputs(r,**shared,**{**opts,"feature_files":{f.sample_id:opts["outcome_files"][y.sample_id]}}),"overlapping")
def disease_tests():
    base=OUT/"subtype"
    base.mkdir()
    label="animal"   # mock declared category, no animal records exist
    people=[animal("SIM-TRAIN","train","D_sham",label),animal("SIM-HOLD","held_out","D_sham",label)]
    def sample(name,owner,modality,component=""):
        return dict(**meta(name,owner,"unit-"+name,label),modality=modality,component=component,
                    source_sha256=digest("synthetic-export-"+name),original_sha256=digest("synthetic-origin-"+name))
    passive=sample("passive","SIM-TRAIN","passive_intrinsic")
    fi=sample("fi","SIM-TRAIN","fi_response")
    epsc=sample("epsc","SIM-TRAIN","synaptic_current","EPSC")
    target=sample("test","SIM-HOLD","spontaneous")
    testepsc=sample("held-current","SIM-HOLD","synaptic_current","EPSC")
    entries=[passive,fi,epsc,target,testepsc]
    r=registry(base,people,entries,label)
    def dossier(r,entry,metric,source=None):
        modality,unit,constraint=d.MEASUREMENTS[metric]
        return dict(schema="lcn-subtype-intake/1",species="Mus musculus",subtype="SCA1",
                    model_line="mock-line",genotype="mock-genotype",genetic_background="mock-background",
                    genotype_method="mock-assay",preparation="terminal_slice",nucleus="Lat",
                    laterality="left",cell_class="glutamatergic",identity_method="mock-identity",
                    source_locator="fictional-nonexistent-source",source_sha256=source or digest("mock-study"),
                    registry_sha256=r.sha256,evidence_label=label,holdout_animal_ids=["SIM-HOLD"],
                    training_subjects=[dict(animal_id="SIM-TRAIN",age=12,age_unit="weeks",disease_stage="mock-stage")],
                    input_measurements=[dict(animal_id=entry["animal_id"],sample_id=entry["sample_id"],
                                             source_sha256=entry["source_sha256"],measurement=metric,unit=unit,
                                             constraint=constraint)])
    blocked=[]
    for k,(mod,_,_) in d.MEASUREMENTS.items():
        if mod!="intrinsic":
            continue
        source=fi if k=="fi_curve" else passive
        path=doc(base/(k+".json"),dossier(r,source,k))
        refuse("csv_to_intake_"+k,lambda:d.load_subtype_intake(path,registry=r),"measurement")
        blocked.append(k)
    assert len(blocked)==5
    alternate=base/"alternate"
    alternate.mkdir()
    as_intrinsic={**passive,"modality":"intrinsic"}
    refuse("intrinsic_csv_import",lambda:registry(alternate,people,[as_intrinsic,target],label),"undeclared sample modality")
    # Direct construction accepts the intake vocabulary but is rejected by the spike policy.
    direct=r.cohort.register([replace(r.resolve("passive"),modality="intrinsic"),r.resolve("test")])
    path=doc(alternate/"direct.json",dossier(direct,as_intrinsic,"capacitance"))
    review=d.load_subtype_intake(path,registry=direct)
    assert not review.missing and not review.receipt()["automatic_activation"]
    pol=m.SpikePolicy("terminal_slice","Lat","left","glutamatergic","cell_attached",33,35,0,1000,digest("detector"),20000)
    refuse("direct_intrinsic_mixed_with_spike_protocol",lambda:pol.validate_roster(direct),"undeclared sample modality")
    p=doc(base/"holdout_document_only.json",dossier(r,epsc,"epsc",target["source_sha256"]))
    intake=d.load_subtype_intake(p,registry=r)
    receipt=intake.receipt()
    assert receipt["status"]=="awaiting_independent_source_review" and not receipt["missing"]
    assert not any(receipt[k] for k in ("automatic_activation","original_payloads_verified","biological_validation",
                                       "holdout_outcomes_read","animal_effect_estimated"))
    doc(base/"intake_receipt.json",receipt)
    p_bad=doc(base/"holdout_input_rejected.json",dossier(r,testepsc,"epsc"))
    refuse("holdout_sample_as_training_input",lambda:d.load_subtype_intake(p_bad,registry=r),"forbidden")
    refuse("registered_holdout_current",lambda:net.load_current_waveform(base/"missing.csv",registry=r,
                                                                         sample_id="held-current"),"forbidden")
    refuse("wrong_component",lambda:d.load_subtype_intake(doc(base/"ipsc_mismatch.json",dossier(r,epsc,"ipsc")),
                                                             registry=r),"receptor")
    results["intake"]=dict(intake_only_modality="intrinsic",blocked_from_csv=blocked,
                          alternate_direct_constructor_status=review.status,
                          top_level_source_is_holdout_digest=receipt,
                          original_payloads_exist=False)
    manifest=net.build_default_manifest()
    key="SCA_unspecified"
    pc="purkinje_to_dn_excitatory_glutamatergic"
    default=next(p.peak_nS for p in manifest.pathways if p.backend_name==pc)
    # Deliberately define a parameter from a known synthetic target in this throwaway experiment.
    known_synthetic_y=3
    value=known_synthetic_y/10
    accepted=[]
    for name,kwargs in [
       ("named_external_scalar",dict(disease_profiles={key:d.DiseaseProfile("scaled_input",{pc:value})})),
       ("legacy_external_scalar",dict(disease_overrides={pc:value})),
       ("explicitly_unchanged_scalar",dict(disease_profiles={key:d.DiseaseProfile("scaled_input",{pc:default})})),
    ]:
        runner=net.FullNetworkRunner(manifest,**kwargs) # configuration only, no run / backend
        accepted.append(dict(case=name,source=runner._profile_source,evidence=runner._profile.evidence_label,
               name=runner._profile.name,peak_nS=runner._profile.pathway_overrides[pc]))
    assert [x["peak_nS"] for x in accepted]==[value,value,default]
    assert all(x["evidence"]=="hypothesis" for x in accepted)
    refuse("dossier_object_as_runtime_profile",lambda:net.FullNetworkRunner(manifest,disease_profiles={key:intake}),"hypothesis")
    refuse("real_subtype_as_runtime_name",lambda:d.DiseaseProfile("SCA1",{pc:value}).snapshot(manifest),"reserved")
    refuse("nonhypothesis_evidence",lambda:d.DiseaseProfile("scaled_input",{pc:value},"animal").snapshot(manifest),"hypothesis")
    refuse("implicit_manifest_override",lambda:replace(manifest,conditions=tuple(
           replace(row,parameter_overrides={pc:value}) if row.name=="D_sham" else row for row in manifest.conditions)).validate(),"implicit")
    refuse("mixed_named_legacy",lambda:net.FullNetworkRunner(manifest,disease_profiles={key:d.DiseaseProfile("scaled_input",{pc:value})},disease_overrides={pc:value}),"mix")
    a=net.NetworkState("DD",{},{})
    b=net.NetworkState("UU",{},{})
    refuse("exchange_paired_treatment",lambda:exchange_origin.declare("paired_treatment",a,b),"engineering")
    refuse("same_replay_without_replay",lambda:exchange_origin.declare("same_replay",a,b),"identical")
    refuse("double_sham_isolated_exposure",lambda:exchange_origin.declare("isolated_synthetic_exposure",a,b),"isolate")
    results["profile"]=dict(default_nS=default,profile_fields=[x.name for x in fields(d.DiseaseProfile)],
        no_backend_constructed=True,accepted_configuration_only=accepted,condition_routes=[
          dict(name=x.name,profile=x.disease_profile,route=x.tus_route) for x in manifest.conditions])
if __name__=="__main__":
    role_tests()
    semantic_tests()
    disease_tests()
    results["refused_controls"]=negative
    doc(OUT/"results.json",results)
    print(json.dumps(dict(commit=results["commit"],fixtures=results["fixtures"],network_runs=0,
              accepted_role_overlaps=len(results["direct_role_overlap"]),
              blocked_intrinsic_csv_mappings=len(results["intake"]["blocked_from_csv"]),
              negative_controls=len(negative),output=str(OUT/"results.json")),ensure_ascii=False,indent=2))
