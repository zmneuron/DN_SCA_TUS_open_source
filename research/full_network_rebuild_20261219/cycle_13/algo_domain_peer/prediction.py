"""Two-version cross-preparation tests on locally generated synthetic records only."""
import csv,io,json,sys,hashlib
from pathlib import Path
from dataclasses import asdict,replace
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parent
job,kind=sys.argv[1:]
assert kind in ("prepare","check","fresh") and Path(job).name==job
OUT=ROOT/job/("legacy" if kind!="fresh" else "fresh")
if kind!="check":
    OUT.mkdir()
source=ROOT/("old" if kind=="prepare" else "tree")/"src"
sys.path.insert(0,str(source))
from dn_sca_tus.full_network import measurements as m,cohort as h,conditional as c,clamp,file_access
from dn_sca_tus.full_network.custody import Custody
assert Path(c.__file__).resolve().is_relative_to(source)
EPHYS=("spontaneous","passive_intrinsic","spike_threshold","fi_response","synaptic_current","synaptic_events","synaptic_summary")
CROSS=(("terminal_slice","in_vivo"),("in_vivo","terminal_slice"))
def sha(x): return hashlib.sha256(x if isinstance(x,bytes) else x.encode()).hexdigest()
def put(path,x): path.write_text(json.dumps(x,indent=2,sort_keys=True)+"\n")
def csvb(fields,seq):
    f=io.StringIO(newline="")
    w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(seq)
    return f.getvalue().encode()
def reg(base):
    r=m.load_registry(base/"animals.csv",base/"samples.csv",evidence_label="synthetic")
    kw=dict(ledger=base/"ledger",custody=Custody(base/"licensed","example"))
    return SimpleNamespace(base=base,r=r,kw=kw,files={"input":base/"input.csv"},targets={"target":base/"target.csv"})
def fixture(name,dev,evalprep):
    base=OUT/name
    base.mkdir()
    people=[dict(animal_id=a,litter_id="fam"+a,split=s,condition="D_sham",batch_id="batch",aliases_json="[]",
                 evidence_label="synthetic") for a,s in (("TRAIN","train"),("EVAL","held_out"))]
    (base/"animals.csv").write_bytes(csvb(m.ANIMAL_HEADER,people))
    policy=m.SpikePolicy(evalprep,"Lat","left","glutamatergic","cell_attached" if evalprep=="terminal_slice" else "extracellular",
                         32,36,0,1000,sha("fictional-detector"),20000)
    artifacts={"code_sha256":b"inert synthetic code","model_sha256":b"mock-model",
               "parameters_sha256":b"mock-parameters","preprocessing_sha256":clamp.summary_preprocessing_bytes()}
    samples=[]; material={}; originals={}
    def add(sid,owner,mod,prep,component=""):
        ident=dict(sample_id=sid,animal_id=owner,unit_id="cell-"+sid,preparation=prep,evidence_label="synthetic",identity_status="confirmed")
        original=("simulated identity only "+sid+" "+prep).encode()
        header=dict(**ident,split="held_out" if owner=="EVAL" else "train",condition="D_sham",nucleus="Lat",laterality="left",
                    cell_class="glutamatergic",temperature_C=34,original_sha256=sha(original))
        if mod=="spontaneous":
            row=dict(**header,recording_mode="cell_attached" if prep=="terminal_slice" else "extracellular",
                     start_ms=0,stop_ms=1000,time_unit="ms",sampling_rate_hz=20000,valid_duration_ms=1000,
                     detector_sha256=policy.detector_sha256,qc_status="valid",spike_count=3,spike_times_ms_json="[90,210,800]")
            buf=csvb(m.SPIKE_HEADER,[row])
        elif sid=="input":
            row=dict(**header,recording_mode="current_clamp",component="",holding_mV="",duration_ms=1000,
                     sampling_rate_hz=20000,event_count="",iei_sd="",preprocessing_sha256=sha(artifacts["preprocessing_sha256"]),
                     feature="capacitance",unit="pF",value=70)
            buf=csvb(c.FEATURE_HEADER,[row])
        else:
            buf=json.dumps(dict(**ident,modality=mod,component=component,synthetic_description_only=True),sort_keys=True).encode()
        material[sid]=buf
        originals[sid]=original
        (base/(sid+".json")).write_bytes(original)
        (base/(sid+".csv")).write_bytes(buf)
        samples.append(dict(**ident,modality=mod,component=component,source_sha256=sha(buf),original_sha256=sha(original)))
    add("input","EVAL","passive_intrinsic",evalprep)
    add("target","EVAL","spontaneous",evalprep)
    for mod in EPHYS:
        add("train-"+mod,"TRAIN",mod,dev,"EPSC" if mod.startswith("synaptic") else "")
    add("matched","TRAIN","fi_response",evalprep)
    add("behavior","TRAIN","beam_trial","behavior")
    (base/"samples.csv").write_bytes(csvb(m.SAMPLE_HEADER,samples))
    obj=reg(base); obj.policy=policy; obj.artifacts=artifacts; obj.material=material; obj.originals=originals; obj.samples=samples; obj.people=people
    put(base/"policy.json",asdict(policy))
    return obj
def declare(sid,action="fit"): return h.DevelopmentUse(action,(sid,))
def freeze(obj,method,uses):
    hashes={k:sha(v) for k,v in obj.artifacts.items()}
    if method=="conditional":
        return c.freeze_inputs(obj.r,**obj.kw,uses=uses,measurement_policy=obj.policy,channels=getattr(obj,"channels",[c.Channel("passive",("capacitance",),1000,sampling_rate_hz=20000)]),
              clamp_files=getattr(obj,"clamp_files",None),clamp_rules=getattr(obj,"rules",()),
              endpoint_names=("firing_rate_hz",),feature_files=obj.files,outcome_files=obj.targets,seed=14,**hashes)
    extra=dict(measurement_policy=obj.policy,sealed_files=m.SealedSpikeFiles(obj.targets)) if method=="ordinary" else {}
    return h.freeze_holdout(obj.r,**obj.kw,uses=uses,split="held_out",endpoints=obj.policy.endpoints(("firing_rate_hz",)),
          predictions=[h.Prediction("EVAL","firing_rate_hz",0.)],model_sha256=hashes["model_sha256"],
          preprocessing_sha256=hashes["preprocessing_sha256"],**extra)
def issue(obj,key): return c.issue_inputs(obj.r,**obj.kw,plan_sha256=key,files=obj.files,clamp_files=getattr(obj,"clamp_files",None))
def response(obj,packet):
    return c.prediction_response(packet,{t:{"firing_rate_hz":0.} for t in packet["rows"]},artifacts=obj.artifacts)
def seal(obj,key,resp): return c.seal_predictions(obj.r,**obj.kw,plan_sha256=key,response=resp)["held_out"]
def reveal(obj,key,manual=False):
    def outcomes():
        manual_access.append(True)
        yield h.Outcome("target","firing_rate_hz",3.)
    return h.unblind_holdout(obj.r,**obj.kw,split="held_out",freeze_sha256=key,
                          outcomes=outcomes() if manual else m.SealedSpikeFiles(obj.targets))
watched={}; events=[]; manual_access=[]; results=[]
def audit(ev,args):
    if ev=="open" and isinstance(args[0],str) and args[0] in watched:
        p=Path(args[0])
        root=watched[args[0]]
        events.append(dict(file=p.name,feature_reserved=(root/c.ACCESS).exists(),disclosure_reserved=(root/"held_out.opened.json").exists()))
sys.addaudithook(audit)
def act(obj,operation,callback,*,expected="ok",marker=None,allowed=()):
    events.clear(); watched.clear(); manual_access.clear()
    root=obj.kw["custody"].location
    watched.update({str(p):root for p in obj.base.iterdir() if p.is_file() and p.name not in ("samples.csv","animals.csv","policy.json")})
    def ledger_state():
        return {str(p.relative_to(obj.base)):sha(p.read_bytes()) for folder in (root,obj.kw["ledger"])
                for p in folder.rglob("*") if p.is_file()}
    snapshot=ledger_state()
    before=(root/marker).exists() if marker else False
    try:
        data=callback(); outcome="ok"
    except ValueError as exc:
        data=None; outcome=str(exc)
    finally:
        watched.clear()
    rec=dict(case=obj.base.name,operation=operation,result=outcome,opens=events.copy(),manual_iterator_reads=len(manual_access),
             ledger_exists=obj.kw["ledger"].exists(),marker=marker,marker_before=before,marker_after=(root/marker).exists() if marker else False)
    rec.update(custody_exists=root.exists(),ledger_content_changed=snapshot!=ledger_state())
    if isinstance(data,dict) and "endpoints" in data:
        for field in ("algorithm_overlap_with_declared_samples","preparation_check","derived_input_lineage_verified",
                      "training_acquisition_verified","animal_confirmatory"):
            rec[field]=data[field]
        for folder in (root,obj.kw["ledger"]):
            for fname in ("held_out.opened.json","held_out.scores.json"):
                saved=json.loads((folder/fname).read_bytes())
                for field in ("declared_ephys_development_samples","algorithm_overlap_with_declared_samples","preparation_check"):
                    assert saved[field]==data[field]
        rec.update(declared_ephys=data.get("declared_ephys_development_samples"),measurement_frozen=data.get("measurement") is not None,
                   prediction_type=data["prediction_type"],mae=data["endpoints"]["firing_rate_hz"]["mae"],
                   biological_validation=data["biological_validation"],algorithm_execution_verified=data["algorithm_execution_verified"])
    results.append(rec)
    assert expected==outcome,(expected,rec)
    assert [e["file"] for e in events]==list(allowed),(allowed,rec)
    assert all(e["feature_reserved"] if e["file"]=="input.csv" else e["disclosure_reserved"] for e in events)
    if expected!="ok":
        assert not manual_access and not before and not rec["marker_after"] and not rec["ledger_content_changed"],rec
        if kind=="fresh":
            assert not rec["ledger_exists"] and not rec["custody_exists"],rec
    elif marker:
        assert not before and rec["marker_after"],rec
    return data
def complete(obj,method,uses):
    key=act(obj,"freeze "+method,lambda:freeze(obj,method,uses))
    if method=="conditional":
        packet=act(obj,"issue",lambda:issue(obj,key),marker=c.ACCESS,allowed=["input.csv"])
        ans=act(obj,"response",lambda:response(obj,packet))
        key=act(obj,"submit",lambda:seal(obj,key,ans),marker="inputs.submitted.json")
    return act(obj,"open "+method,lambda:reveal(obj,key,manual=method=="manual"),marker="held_out.opened.json",
               allowed=[] if method=="manual" else ["target.csv"])
DIRECT="algorithm payload and holdout differ in ephys preparation"
UNDECL="algorithm payload matches an undeclared development sample"
BLOCK_HOLD="holdout payload reused in a development or algorithm role"
BLOCK_DT="D_TUS payload forbidden during prospective development"
NEED_POLICY="measured holdout requires a frozen measurement policy"
ROLES={"ordinary":("model","preprocessing","detector"),
       "conditional":("code","model","parameters","preprocessing","detector","acquisition_filter")}
PATHS=("source","original")
def reload(obj,evidence="synthetic"):
    (obj.base/"animals.csv").write_bytes(csvb(m.ANIMAL_HEADER,obj.people))
    (obj.base/"samples.csv").write_bytes(csvb(m.SAMPLE_HEADER,obj.samples))
    put(obj.base/"policy.json",asdict(obj.policy))
    obj.r=m.load_registry(obj.base/"animals.csv",obj.base/"samples.csv",evidence_label=evidence)
def editrow(obj,sid):
    return next(row for row in obj.samples if row["sample_id"]==sid)
def replace_bytes(obj,sid,part,value):
    store=obj.material if part=="source" else obj.originals
    store[sid]=value
    (obj.base/(sid+(".csv" if part=="source" else ".json"))).write_bytes(value)
    editrow(obj,sid)[part+"_sha256"]=sha(value)
def set_role(obj,mode,role,part,sid):
    # A conditional preprocessor is itself frozen to canonical, version-specific bytes.
    if mode=="conditional" and role=="preprocessing":
        assert sid!="target"
        replace_bytes(obj,sid,part,obj.artifacts["preprocessing_sha256"])
    buf=(obj.material if part=="source" else obj.originals)[sid]
    if role=="acquisition_filter":
        editrow(obj,"input").update(modality="synaptic_summary",component="EPSC")
        obj.channels=[c.Channel("EPSC",("event_rate",),1000,-65,sampling_rate_hz=20000)]
        obj.rules=[clamp.ClampRule("EPSC",-1,0.,5.,10,2,1,20.,0.2,3.,sha(buf))]
        obj.clamp_files={"input":obj.base/"input.json"}
        obj.artifacts["preprocessing_sha256"]=clamp.preprocessing_bytes(obj.channels,obj.rules)
        # Only metadata checked, no waveform detection is attempted.
        f,=m.exact_rows(obj.material["input"],c.FEATURE_HEADER)
        f.update(component="EPSC",recording_mode="voltage_clamp",holding_mV="-65",feature="event_rate",unit="Hz",
                 value="1",event_count="1",preprocessing_sha256=sha(obj.artifacts["preprocessing_sha256"]))
        replace_bytes(obj,"input","source",csvb(c.FEATURE_HEADER,[f]))
    elif role=="detector":
        obj.policy=replace(obj.policy,detector_sha256=sha(buf))
        if sid!="target":
            f,=m.exact_rows(obj.material["target"],m.SPIKE_HEADER)
            f.update(detector_sha256=obj.policy.detector_sha256)
            replace_bytes(obj,"target","source",csvb(m.SPIKE_HEADER,[f]))
    else:
        obj.artifacts[role+"_sha256"]=buf
    reload(obj)
    assert getattr(obj.r.resolve(sid),part+"_sha256")==sha(buf)
def verify_score(score,n,overlap):
    assert score["declared_ephys_development_samples"]==n
    assert score["algorithm_overlap_with_declared_samples"]==overlap
    assert score["preparation_check"]==("no_measurement_policy_unchecked" if n is None else
                                           "matched_declared_ephys_only" if n else "no_development_ephys_declared")
    assert (score["measurement"] is None)==(n is None)
    assert not any(score[k] for k in ("biological_validation","algorithm_execution_verified","animal_confirmatory",
                                       "training_acquisition_verified","derived_input_lineage_verified"))
    assert score["progression"]["scientific_validation"] is False
    assert score["endpoints"]["firing_rate_hz"]["mae"]==3.
    assert len(manual_access)==(1 if n is None else 0)
def legacy_case(index,obj,mode,phase,uses,error=None,counts=None):
    row=dict(case=obj.base.name,mode=mode,phase=phase,registry=obj.r.sha256,error=error,counts=counts,
             nested=hasattr(obj,"clamp_files"))
    row["key"]=act(obj,"old freeze "+mode,lambda:freeze(obj,mode,uses))
    if mode=="conditional" and phase in ("submit","open"):
        packet=act(obj,"old issue",lambda:issue(obj,row["key"]),marker=c.ACCESS,allowed=["input.csv"])
        row["response"]=act(obj,"old response",lambda:response(obj,packet))
        if phase=="open":
            row["key"]=act(obj,"old submit",lambda:seal(obj,row["key"],row["response"]),marker="inputs.submitted.json")
    index.append(row)
def rolegrid():
    for i,pair in enumerate(CROSS):
        for mode,roles in ROLES.items():
            for role in roles:
                for part in PATHS:
                    yield i,pair,mode,role,part
def prepare_old():
    index=[]
    for i,pair,mode,role,part in rolegrid():
        phases=("open",) if mode=="ordinary" else ("issue",) if role=="acquisition_filter" else ("issue","submit","open")
        for phase in phases:
            obj=fixture(f"direct_{i}_{mode}_{role}_{part}_{phase}",*pair)
            set_role(obj,mode,role,part,"train-spontaneous")
            legacy_case(index,obj,mode,phase,[declare("matched")],DIRECT)
    for i,pair in enumerate(CROSS):
        for mode,role in (("ordinary","model"),("conditional","parameters")):
            for scenario in ("undeclared","declared","clean"):
                obj=fixture(f"{scenario}_{i}_{mode}",*pair)
                if scenario!="clean":
                    set_role(obj,mode,role,"source","matched")
                uses=[declare("behavior")]
                if scenario!="undeclared":
                    uses+=[declare("matched"),declare("matched","preprocess")]
                legacy_case(index,obj,mode,"open",uses,UNDECL if scenario=="undeclared" else None,
                            (1,int(scenario=="declared")))
        obj=fixture(f"manual_{i}",*pair)
        obj.artifacts["model_sha256"]=obj.material["train-spontaneous"]
        legacy_case(index,obj,"manual","open",[declare("train-spontaneous")],counts=(None,None))
    put(OUT/"index.json",index)
def check_old():
    for row in json.loads((OUT/"index.json").read_bytes()):
        obj=reg(OUT/row["case"])
        if row["nested"]:
            obj.clamp_files={"input":obj.base/"input.json"}
        assert obj.r.sha256==row["registry"] and obj.kw["ledger"].exists()
        key=row["key"]
        if row["phase"]=="issue":
            act(obj,"issue",lambda:issue(obj,key),expected=row["error"],marker=c.ACCESS)
        elif row["phase"]=="submit":
            act(obj,"submit",lambda:seal(obj,key,row["response"]),expected=row["error"],marker="inputs.submitted.json")
        else:
            manual=row["mode"]=="manual"
            s=act(obj,"open "+row["mode"],lambda:reveal(obj,key,manual),
                  expected=row["error"] or "ok",marker="held_out.opened.json",
                  allowed=[] if row["error"] or manual else ["target.csv"])
            if s is not None:
                verify_score(s,*row["counts"])
def fresh():
    for i,pair,mode,role,part in rolegrid():
        for scenario,sid,uses,expected in (("direct","train-spontaneous",[declare("matched")],DIRECT),
                                          ("unused","train-spontaneous",[],DIRECT),
                                          ("undeclared","matched",[declare("behavior")],UNDECL)):
            obj=fixture(f"{scenario}_{i}_{mode}_{role}_{part}",*pair)
            set_role(obj,mode,role,part,sid)
            act(obj,"freeze "+mode,lambda:freeze(obj,mode,uses),expected=expected)
    for i,pair in enumerate(CROSS):
        for mode,role in (("ordinary","model"),("conditional","parameters")):
            for scenario,sid,expected in (("holdout","target",BLOCK_HOLD),("dtus","train-spontaneous",BLOCK_DT),
                                          ("unlisted_beh","behavior",UNDECL)):
                obj=fixture(f"{scenario}_{i}_{mode}",*pair)
                if scenario=="dtus":
                    obj.people[0]["condition"]="D_TUS"
                set_role(obj,mode,role,"original",sid)
                act(obj,"freeze "+mode,lambda:freeze(obj,mode,[]),expected=expected)
            for scenario,uses,n,overlap in (
                ("declared",[declare("matched"),declare("matched","preprocess"),declare("behavior")],1,1),
                ("tworoles",[declare("matched"),declare("matched","preprocess")],1,1),
                ("twoids",[declare("matched"),declare("behavior")],1,2),
                ("beh_only",[declare("behavior")],0,1),
                ("none",[],0,0),
                ("unused_clean",[declare("matched")],1,0),
                ("recoded",[declare("matched")],1,0)):
                obj=fixture(f"{scenario}_{i}_{mode}",*pair)
                if scenario in ("declared","tworoles","twoids"):
                    set_role(obj,mode,role,"source","matched")
                    if scenario in ("tworoles","twoids"):
                        set_role(obj,mode,"detector","original","matched" if scenario=="tworoles" else "behavior")
                elif scenario=="beh_only":
                    set_role(obj,mode,role,"original","behavior")
                elif scenario=="recoded":
                    data=obj.material["train-spontaneous"]
                    alt=data.replace(b"\r\n",b"\n")
                    assert sha(data)!=sha(alt) and list(m.exact_rows(data,m.SPIKE_HEADER))==list(m.exact_rows(alt,m.SPIKE_HEADER))
                    assert sha(alt) not in {v for sample in obj.r.samples for v in (sample.source_sha256,sample.original_sha256)}
                    obj.artifacts[role+"_sha256"]=alt
                    (obj.base/"equivalent.csv").write_bytes(alt)
                    put(obj.base/"recode.json",dict(registered=sha(data),recoded=sha(alt),all_fields_equal=True,role=role))
                verify_score(complete(obj,mode,uses),n,overlap)
        obj=fixture(f"manual_{i}",*pair)
        obj.artifacts["model_sha256"]=obj.material["train-spontaneous"]
        verify_score(complete(obj,"manual",[declare("train-spontaneous")]),None,None)
    for evidence in ("animal","public-neighbor"):
        obj=fixture("mock_label_"+evidence,*CROSS[0])
        # Synthetic metadata labels only. No animal or public files involved.
        for p in obj.people+obj.samples:
            p["evidence_label"]=evidence
        reload(obj,evidence)
        act(obj,"freeze manual",lambda:freeze(obj,"manual",[]),expected=NEED_POLICY)
if kind=="prepare": prepare_old()
if kind=="check": check_old()
if kind=="fresh": fresh()
put(OUT/(kind+".json"),results)
print(kind,len(results),"operations",sum(r["result"]!="ok" for r in results),"rejected")
