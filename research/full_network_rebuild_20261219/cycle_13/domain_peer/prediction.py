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
    samples=[]; material={}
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
        (base/(sid+".csv")).write_bytes(buf)
        samples.append(dict(**ident,modality=mod,component=component,source_sha256=sha(buf),original_sha256=sha(original)))
    add("input","EVAL","passive_intrinsic",evalprep)
    add("target","EVAL","spontaneous",evalprep)
    for mod in EPHYS:
        add("train-"+mod,"TRAIN",mod,dev,"EPSC" if mod.startswith("synaptic") else "")
    add("matched","TRAIN","fi_response",evalprep)
    add("behavior","TRAIN","beam_trial","behavior")
    (base/"samples.csv").write_bytes(csvb(m.SAMPLE_HEADER,samples))
    obj=reg(base); obj.policy=policy; obj.artifacts=artifacts; obj.material=material
    put(base/"policy.json",asdict(policy))
    return obj
def declare(sid,action="fit"): return h.DevelopmentUse(action,(sid,))
def freeze(obj,method,uses):
    hashes={k:sha(v) for k,v in obj.artifacts.items()}
    if method=="conditional":
        return c.freeze_inputs(obj.r,**obj.kw,uses=uses,measurement_policy=obj.policy,channels=[c.Channel("passive",("capacitance",),1000,sampling_rate_hz=20000)],
              endpoint_names=("firing_rate_hz",),feature_files=obj.files,outcome_files=obj.targets,seed=14,**hashes)
    extra=dict(measurement_policy=obj.policy,sealed_files=m.SealedSpikeFiles(obj.targets)) if method=="ordinary" else {}
    return h.freeze_holdout(obj.r,**obj.kw,uses=uses,split="held_out",endpoints=obj.policy.endpoints(("firing_rate_hz",)),
          predictions=[h.Prediction("EVAL","firing_rate_hz",0.)],model_sha256=hashes["model_sha256"],
          preprocessing_sha256=hashes["preprocessing_sha256"],**extra)
def issue(obj,key): return c.issue_inputs(obj.r,**obj.kw,plan_sha256=key,files=obj.files)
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
    watched.update({str(p):root for p in obj.base.glob("*.csv") if p.name not in ("samples.csv","animals.csv")})
    before=(root/marker).exists() if marker else False
    try:
        data=callback(); outcome="ok"
    except ValueError as exc:
        data=None; outcome=str(exc)
    finally:
        watched.clear()
    rec=dict(case=obj.base.name,operation=operation,result=outcome,opens=events.copy(),manual_iterator_reads=len(manual_access),
             ledger_exists=obj.kw["ledger"].exists(),marker=marker,marker_before=before,marker_after=(root/marker).exists() if marker else False)
    if isinstance(data,dict) and "endpoints" in data:
        rec.update(declared_ephys=data.get("declared_ephys_development_samples"),measurement_frozen=data.get("measurement") is not None,
                   prediction_type=data["prediction_type"],mae=data["endpoints"]["firing_rate_hz"]["mae"],
                   biological_validation=data["biological_validation"],algorithm_execution_verified=data["algorithm_execution_verified"])
    results.append(rec)
    assert expected in outcome,(expected,rec)
    assert [e["file"] for e in events]==list(allowed),(allowed,rec)
    assert all(e["feature_reserved"] if e["file"]=="input.csv" else e["disclosure_reserved"] for e in events)
    if expected!="ok":
        assert not manual_access and not before and not rec["marker_after"]
    return data
def complete(obj,method,uses):
    key=act(obj,"freeze "+method,lambda:freeze(obj,method,uses))
    if method=="conditional":
        packet=act(obj,"issue",lambda:issue(obj,key),marker=c.ACCESS,allowed=["input.csv"])
        ans=response(obj,packet)
        key=act(obj,"submit",lambda:seal(obj,key,ans),marker="inputs.submitted.json")
    return act(obj,"open "+method,lambda:reveal(obj,key,manual=method=="manual"),marker="held_out.opened.json",
               allowed=[] if method=="manual" else ["target.csv"])
def create_old():
    index=[]
    for i,(train,held) in enumerate(CROSS):
        for phase in ("issue","submit","conditional_open","ordinary_open","manual_open"):
            mode=phase.split("_")[0] if phase.endswith("open") else "conditional"
            obj=fixture(f"cross{i}_"+phase,train,held)
            uses=[declare("train-spike_threshold")]
            row=dict(case=obj.base.name,phase=phase,train=train,held=held,registry=obj.r.sha256)
            row["key"]=act(obj,"old freeze "+mode,lambda:freeze(obj,mode,uses))
            if phase in ("submit","conditional_open"):
                packet=act(obj,"old issue",lambda:issue(obj,row["key"]),marker=c.ACCESS,allowed=["input.csv"])
                row["response"]=response(obj,packet)
                if phase=="conditional_open":
                    row["key"]=act(obj,"old submit",lambda:seal(obj,row["key"],row["response"]),marker="inputs.submitted.json")
            index.append(row)
    for mode in ("conditional","ordinary"):
        for cross in (True,False):
            obj=fixture("legacy_artifact_"+mode if cross else "legacy_clean_"+mode,*CROSS[0])
            role="parameters_sha256" if mode=="conditional" else "model_sha256"
            if cross:
                obj.artifacts[role]=obj.material["train-spontaneous"]
            key=act(obj,"old freeze "+mode,lambda:freeze(obj,mode,[declare("matched")]))
            if mode=="conditional":
                packet=act(obj,"old issue",lambda:issue(obj,key),marker=c.ACCESS,allowed=["input.csv"])
                resp=response(obj,packet)
                key=act(obj,"old submit",lambda:seal(obj,key,resp),marker="inputs.submitted.json")
            index.append(dict(case=obj.base.name,phase="artifact_open" if cross else "clean_open",train=CROSS[0][0],
                         held=CROSS[0][1],registry=obj.r.sha256,key=key,role=role))
    put(OUT/"index.json",index)
def check_old():
    for row in json.loads((OUT/"index.json").read_bytes()):
        obj=reg(OUT/row["case"])
        assert row["registry"]==obj.r.sha256
        phase=row["phase"]
        error="development and holdout ephys differ in preparation"
        if phase=="issue":
            act(obj,phase,lambda:issue(obj,row["key"]),expected=error,marker=c.ACCESS)
        elif phase=="submit":
            act(obj,phase,lambda:seal(obj,row["key"],row["response"]),expected=error,marker="inputs.submitted.json")
        elif phase in ("clean_open","artifact_open"):
            value=act(obj,phase,lambda:reveal(obj,row["key"]),marker="held_out.opened.json",allowed=["target.csv"])
            assert value["declared_ephys_development_samples"]==1 and not value["algorithm_execution_verified"]
        elif phase=="manual_open":
            act(obj,phase,lambda:reveal(obj,row["key"],True),marker="held_out.opened.json")
        else:
            act(obj,phase,lambda:reveal(obj,row["key"]),expected=error,marker="held_out.opened.json")
def current():
    for i,(train,held) in enumerate(CROSS):
        obj=fixture("fresh_collisions_"+str(i),train,held)
        for method in ("ordinary","conditional"):
            for mod in EPHYS:
                uses=[declare("train-"+mod)]
                act(obj,method+"_"+mod,lambda:freeze(obj,method,uses),expected="development and holdout ephys differ in preparation")
                assert not obj.kw["ledger"].exists()
        for method in ("ordinary","conditional"):
            obj=fixture("control_"+str(i)+"_"+method,train,held)
            s=complete(obj,method,[declare("matched"),declare("matched","preprocess"),declare("behavior")])
            assert s["declared_ephys_development_samples"]==1
    for method,role in [("ordinary","model_sha256"),("conditional","parameters_sha256")]:
        obj=fixture("cross_bytes_"+method,*CROSS[0])
        # The cross-preparation record is in the very same registry. No outside file is opened as an artifact.
        obj.artifacts[role]=obj.material["train-spontaneous"]
        assert sha(obj.artifacts[role])==obj.r.resolve("train-spontaneous").source_sha256
        s=complete(obj,method,[declare("matched")])
        assert s["declared_ephys_development_samples"]==1 and not s["algorithm_execution_verified"]
    # Explicitly limit the no-policy boundary to unrestricted synthetic Outcome.
    obj=fixture("manual_synthetic",*CROSS[0])
    s=complete(obj,"manual",[declare("train-spontaneous")])
    assert s["declared_ephys_development_samples"] is None and not s["biological_validation"]
if kind=="prepare": create_old()
if kind=="check": check_old()
if kind=="fresh": current()
put(OUT/(kind+".json"),results)
print(kind,len(results),"operations",sum(r["result"]!="ok" for r in results),"rejected")
