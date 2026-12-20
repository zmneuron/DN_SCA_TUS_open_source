"""Only synthetic role and release-attempt checks. No backend or network."""
from pathlib import Path
from hashlib import sha256
from dataclasses import replace, asdict
import csv, io, json, sys
ROOT=Path(__file__).resolve().parent
name,version,stage=sys.argv[1:]
assert Path(name).name==name and name not in (".","..")
assert version in ("old_2d1ac473","old_ce811240","tree")
assert stage in ("prepare","mismatch","restore","spent","current","summary")
OUT=ROOT/name/version
if stage in ("prepare","current"):
    OUT.mkdir(exist_ok=False)
code=version if stage in ("prepare","restore") else "tree"
source=ROOT/code/"src"
sys.path.insert(0,str(source))
from dn_sca_tus.full_network import conditional as c, cohort as h, measurements as m, clamp, file_access
from dn_sca_tus.full_network.custody import Custody
assert Path(c.__file__).resolve().is_relative_to(source)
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
def predictions(packet, value):
    return {token:dict(firing_rate_hz=value(row)) for token,row in packet["rows"].items()}
def train_case(case_name,condition):
    case=study(case_name,truth=(3,7),features=(80,100),label="animal",paired=True)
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
    write(base/"original-train.txt",b"independent training fixture")
    assert digest(data)==training.source_sha256 and digest(b"independent training fixture")==training.original_sha256
    return case,training,data

watched={}
opens=[]
root_watch=None
records=[]
def audit(ev,args):
    if ev=="open" and isinstance(args[0],str) and args[0] in watched:
        opens.append(dict(file=watched[args[0]],reserved=(root_watch/c.ACCESS).exists()))
sys.addaudithook(audit)
def check(title,base,fn,expected=None,reads=None):
    global root_watch
    watched.clear()
    opens.clear()
    root_watch=Custody(base/"custody","synthetic-fixture").location
    watched.update({str(p):p.name for glob in ("feature-*.csv","spikes-*.csv","train-spikes.csv","original-train.txt")
                    for p in base.glob(glob)})
    def state():
        return {f:(root_watch/f).exists() for f in (c.ACCESS,"inputs.failed.json",c.ISSUED,"held_out.opened.json")}
    before=state()
    try:
        result=fn()
    except ValueError as exc:
        assert expected is not None and expected in str(exc),(title,expected,str(exc))
        error=str(exc)
        result=None
    else:
        assert expected is None,(title,"unexpected acceptance")
        error=None
    after=state()
    watched.clear()
    assert [row["file"] for row in opens]==(reads or []),(title,opens,reads)
    assert all(x["reserved"] for x in opens)
    records.append(dict(case=base.name,operation=title,code=code,error=error,opens=opens.copy(),before=before,after=after,
                        ledger_exists=(base/"ledger").exists()))
    return result
def obj(base,full=False):
    reg=m.load_registry(base/("full-animals.csv" if full else "animals.csv"),
                         base/("full-samples.csv" if full else "samples.csv"),evidence_label="animal" if full else "synthetic")
    shared=dict(ledger=base/"ledger",custody=Custody(base/"custody","synthetic-fixture"))
    meta=json.loads((base/"frozen.json").read_bytes())
    assert reg.sha256==meta["registry"]
    root=shared["custody"].location
    assert digest((root/c.PLAN).read_bytes())==meta["plan"]
    files={s.sample_id:base/(s.sample_id+".csv") for s in reg.samples if s.modality=="passive_intrinsic"}
    return reg,shared,meta,files,root
def prepare_plan(case):
    base,r,shared,opts,arts,splits=case
    p=check("freeze",base,lambda:c.freeze_inputs(r,**shared,**opts))
    doc(base/"frozen.json",dict(registry=r.sha256,plan=p))
    assert not (shared["custody"].location/c.ACCESS).exists()
    return p
def release(base,op,expected=None,reads=None,full=False):
    r,shared,info,files,root=obj(base,full)
    outcome=check(op,base,lambda:c.issue_inputs(r,**shared,plan_sha256=info["plan"],files=files),expected,reads)
    assert digest((root/c.PLAN).read_bytes())==info["plan"]
    if outcome:
        doc(base/"packet.json",outcome)
    return outcome
def verify_unused(base):
    root=Custody(base/"custody","synthetic-fixture").location
    assert not any((root/n).exists() for n in (c.ACCESS,"inputs.failed.json",c.ISSUED))
    assert not (base/"ledger"/c.ISSUED).exists()
def consume(base,invalid=False):
    if invalid:
        release(base,"first reading, invalid data","outside its domain",["feature-0.csv"])
        root=Custody(base/"custody","synthetic-fixture").location
        assert (root/c.ACCESS).exists() and (root/"inputs.failed.json").exists() and not (root/c.ISSUED).exists()
    else:
        packet=release(base,"first reading, valid",reads=["feature-0.csv"])
        assert len(packet["rows"])==1 and next(iter(packet["rows"].values()))["passive.input_resistance"]==80.
    release(base,"same-code retry","already attempted")
if stage=="prepare":
    for tag,feature in (("clean",80),("invalid",-1),("prior_failure",-1)):
        case=study(tag,features=(feature,))
        prepare_plan(case)
        if tag=="prior_failure":
            consume(case[0],True)
    if version=="old_ce811240":
        # Distinguish a forbidden identity from a pure version mismatch on a real old plan.
        for tag in ("legacy_forbidden_before_issue","legacy_forbidden_already_sealed"):
            case,training,data=train_case(tag,"D_TUS")
            base,r,shared,opts,arts,splits=case
            opts["parameters_sha256"]=training.source_sha256
            plan=prepare_plan(case)
            if tag.endswith("sealed"):
                packet=release(base,"legacy issue for sealed conflict",reads=["feature-0.csv","feature-1.csv"],full=True)
                approved={k:p.read_bytes() for k,p in arts.items()}
                approved["parameters_sha256"]=data
                response=c.prediction_response(packet,predictions(packet,lambda _:0),artifacts=approved)
                keys=check("legacy seal",base,lambda:c.seal_predictions(r,**shared,plan_sha256=plan,response=response))
                doc(base/"seal-keys.json",keys)
if stage=="mismatch":
    for tag in ("clean","invalid"):
        base=OUT/tag
        verify_unused(base)
        assert digest(clamp.summary_preprocessing_bytes())!=digest((base/"preprocessing_sha256").read_bytes())
        release(base,"wrong-version preflight","preprocessing artifact")
        verify_unused(base)
        release(base,"repeat wrong-version preflight","preprocessing artifact")
        verify_unused(base)
    release(OUT/"prior_failure","cross-version retry after prior failure","already attempted")
    if version=="old_ce811240":
        base=OUT/"legacy_forbidden_before_issue"
        release(base,"old forbidden before version mismatch","D_TUS payload",full=True)
        verify_unused(base)
        base=OUT/"legacy_forbidden_already_sealed"
        r,shared,info,files,root=obj(base,True)
        key=json.loads((base/"seal-keys.json").read_bytes())["held_out"]
        check("forbidden legacy sealed unblind",base,lambda:h.unblind_holdout(r,**shared,split="held_out",
                   freeze_sha256=key,outcomes=m.SealedSpikeFiles({"spikes-0":base/"spikes-0.csv"})),"D_TUS payload")
        assert not (root/"held_out.opened.json").exists() and not (base/"ledger"/"held_out.opened.json").exists()
if stage=="restore":
    for tag in ("clean","invalid"):
        base=OUT/tag
        verify_unused(base)
        assert clamp.summary_preprocessing_bytes()==(base/"preprocessing_sha256").read_bytes()
        consume(base,tag=="invalid")
    release(OUT/"prior_failure","restored-code retry after prior failure","already attempted")
if stage=="spent":
    for tag in ("clean","invalid","prior_failure"):
        release(OUT/tag,"new-code retry after prior access","already attempted")
if stage in ("prepare","mismatch","restore","spent"):
    doc(OUT/(stage+".json"),records)
    print(version,stage,len(records),"audited operations")
def current_roles():
    case,training,data=train_case("train_tus","D_TUS")
    base,r,shared,opts,arts,splits=case
    policy=opts["measurement_policy"]
    uses=(h.DevelopmentUse("fit",("train-spikes",)),)
    check("explicit train D_TUS fit",base,lambda:c.freeze_inputs(r,**shared,**{**opts,"uses":uses}),"D_TUS outcomes")
    assert not shared["ledger"].exists()
    # All negative probes are non-consuming and share the identical registered study.
    for field in ("source_sha256","original_sha256"):
        key=getattr(training,field)
        if field=="original_sha256":
            key=key.upper()
        for role in ("model_sha256","parameters_sha256","preprocessing_sha256","code_sha256","detector_sha256"):
            changed=dict(opts)
            if role=="detector_sha256":
                changed["measurement_policy"]=replace(policy,detector_sha256=key)
            else:
                changed[role]=key
            check("conditional "+role+" <- "+field,base,lambda:c.freeze_inputs(r,**shared,**changed),"D_TUS payload")
            assert not shared["ledger"].exists() and not shared["custody"].location.exists()
        plain_sources=file_access.handoff_bytes(r,outcome_files=opts["outcome_files"])
        for role in ("model_sha256","preprocessing_sha256"):
            direct=dict(split="held_out",measurement_policy=policy,endpoints=policy.endpoints(("firing_rate_hz",)),uses=(),
                  sealed_files=m.SealedSpikeFiles(opts["outcome_files"]),predictions=[h.Prediction("SIM-0","firing_rate_hz",0.)],
                  model_sha256=opts["model_sha256"],preprocessing_sha256=opts["preprocessing_sha256"],
                  handoff=file_access.SourceHandoff(plain_sources,digest(plain_sources)))
            direct[role]=key
            check("ordinary "+role+" <- "+field,base,lambda:h.freeze_holdout(r,**shared,**direct),"D_TUS payload")
            assert not shared["ledger"].exists() and not shared["custody"].location.exists()
    # Negative control of a true, unchanged train source. The accepted source is not used as algorithm bytes.
    case,training,data=train_case("train_sham","D_sham")
    base,r,shared,opts,arts,splits=case
    assert r.authorize("fit",["train-spikes"])==(training,)
    r.check_development_sources(training.source_sha256,training.original_sha256.upper())
    opts["uses"]=uses
    plan=prepare_plan(case)
    packet=release(base,"D_sham legitimate issue",reads=["feature-0.csv","feature-1.csv"],full=True)
    approved={k:p.read_bytes() for k,p in arts.items()}
    response=c.prediction_response(packet,predictions(packet,lambda _:0.),artifacts=approved)
    keys=check("D_sham legitimate seal",base,lambda:c.seal_predictions(r,**shared,plan_sha256=plan,response=response))
    for split,paths in splits.items():
        scored=check("D_sham declared fit then "+split,base,lambda:h.unblind_holdout(r,**shared,split=split,
                     freeze_sha256=keys[split],outcomes=m.SealedSpikeFiles(paths)),reads=[p.name for p in paths.values()])
        assert not scored["algorithm_execution_verified"] and not scored["biological_validation"]
        assert scored["registered_holdout_overlap_checked"] and not scored["derived_input_lineage_verified"]
        frozen=json.loads((shared["ledger"]/(split+".freeze.json")).read_bytes())
        assert frozen["uses"]==[dict(action="fit",sample_ids=["train-spikes"])]
    # Confirm malformed data consume a current-version attempt, even when no version was changed.
    case=study("current_invalid",features=(-1,))
    prepare_plan(case)
    consume(case[0],True)
if stage=="current":
    current_roles()
    doc(OUT/"current.json",records)
    print(version,stage,len(records),"audited operations")
if stage=="summary":
    allrows=[]
    for v in ("old_2d1ac473","old_ce811240","tree"):
        for step in (("current",) if v=="tree" else ("prepare","mismatch","restore","spent")):
            seq=json.loads((ROOT/name/v/(step+".json")).read_bytes())
            allrows.extend(dict(version=v,stage=step,**o) for o in seq)
    doc(ROOT/name/"operations.json",allrows)
    def rows(keyword):
        return [o for o in allrows if keyword in o["operation"]]
    mismatches=rows("wrong-version preflight")
    assert len(mismatches)==8 and all(not any(o["after"].values()) and o["opens"]==[] for o in mismatches)
    retries=rows("retry")
    assert all(o["opens"]==[] and "already attempted" in o["error"] for o in retries)
    collisions=rows(" <- ")
    assert len(collisions)==14 and all(not o["ledger_exists"] and o["opens"]==[] and "D_TUS payload" in o["error"] for o in collisions)
    controls=rows("D_sham declared fit then ")
    assert len(controls)==2 and all(o["error"] is None for o in controls)
    results=dict(commit="1a310585e006d008b0147499acfc5f1feba7e4d0",legacy_versions=["2d1ac473","ce811240"],
                specimens="synthetic only, including cases with mock animal labels",network_runs=0,
                preflight_mismatch_attempts=len(mismatches),distinct_untouched_plans=4,
                reads_during_mismatch=0,permits_consumed_by_mismatch=0,clean_legacy_resume_once=2,
                previously_unopened_malformed_legacy_data_spent_on_first_read=2,prior_failures_retained=2,
                current_bad_data_spent_on_first_read=1,blocked_retry_checks=len(retries),retry_reads=0,
                D_TUS_forbidden_conditionals=len(rows("conditional ")),D_TUS_forbidden_ordinary=len(rows("ordinary ")),
                D_TUS_explicit_fit_blocked=True,D_TUS_old_pre_issue_blocked=True,D_TUS_old_sealed_before_unblind_blocked=True,
                D_sham_explicit_training_declaration_scored_splits=2,algorithm_execution_verified=False,biological_validation=False,
                monitored_operations=len(allrows))
    assert results["D_TUS_forbidden_conditionals"]==10 and results["D_TUS_forbidden_ordinary"]==4
    doc(ROOT/name/"results.json",results)
    print(json.dumps(results,indent=2))
