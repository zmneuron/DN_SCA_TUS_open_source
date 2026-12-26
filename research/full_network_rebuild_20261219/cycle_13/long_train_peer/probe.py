"""Pinned synthetic measurement and score probe. Run with replay.sh only."""
from pathlib import Path
from dataclasses import asdict
from decimal import Decimal, localcontext
from hashlib import sha256
from fractions import Fraction
import csv, io, json, math, os, sys, traceback
from itertools import groupby
from statistics import median
ROOT=Path(__file__).resolve().parent
sys.path[0:0]=[str(ROOT/"pinned/src"),"/root/.cache/dn-sca-tus-arm64/lib/python3.10/site-packages"]
import numpy as np
from dn_sca_tus.full_network import measurements as m, conditional as cd, clamp as cl, cohort as ch, custody as cu, file_access as fa
from dn_sca_tus.full_network.backend import neural
for mod in (m, cd, cl, ch, cu, fa, neural):
    assert Path(mod.__file__).resolve().is_relative_to(ROOT/"pinned/src")
assert neural._library.cache_info().currsize == 0
OUT=Path(sys.argv[1]).resolve()
assert OUT.is_relative_to(ROOT)
OUT.mkdir(parents=True,exist_ok=False)
def write(path,value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False,sort_keys=True,allow_nan=False)+"\n")
def digest(payload):
    return sha256(payload if isinstance(payload,bytes) else str(payload).encode()).hexdigest()
def csvwrite(path,keys,rows):
    with path.open("x",encoding="utf-8",newline="") as fh:
        w=csv.DictWriter(fh,keys)
        w.writeheader()
        w.writerows(rows)
def spelling(x):
    with localcontext() as ctx:
        ctx.prec=110
        f=Fraction(x)
        d=Decimal(f.numerator)/Decimal(f.denominator)
        assert Fraction(d)==f
        return format(d,"f")
def policy(duration=1000,rate=20000,start=0):
    return m.SpikePolicy("synthetic","Lat","left","glutamatergic","cell_attached",
                         30,37,start,duration+start,digest("synthetic-detector"),rate)
def base(owner,name,split):
    return dict(sample_id=name,animal_id=owner,unit_id="u"+name,split=split,condition="H_sham",
                evidence_label="synthetic",preparation="synthetic",identity_status="confirmed",
                nucleus="Lat",laterality="left",cell_class="glutamatergic",temperature_C="34")
def register(data,source,modality):
    return {**{k:data[k] for k in ("sample_id","animal_id","preparation","identity_status","evidence_label","unit_id","original_sha256")},
            "source_sha256":digest(source.read_bytes()),"modality":modality,"component":data.get("component","")}
def setup(directory,pol,entries,features=None):
    directory.mkdir()
    animals={}
    samples=[]
    sources={}
    for owner,name,split,times,change in entries:
        animals[owner]=dict(animal_id=owner,litter_id="L"+owner,split=split,condition="H_sham",batch_id="B1",
                            aliases_json="[]",evidence_label="synthetic")
        row=dict(base(owner,name,split), recording_mode=pol.recording_mode,
                 start_ms=pol.start_ms,stop_ms=pol.stop_ms,time_unit="ms",sampling_rate_hz=pol.sampling_rate_hz,
                 valid_duration_ms=spelling(Fraction(str(pol.stop_ms))-Fraction(str(pol.start_ms))),
                 detector_sha256=pol.detector_sha256,original_sha256=digest("synthetic-"+name),qc_status="valid",
                 spike_count=len(times),spike_times_ms_json="["+",".join(spelling(t) for t in times)+"]")
        row.update(change)
        path=directory/(name+".csv")
        csvwrite(path,m.SPIKE_HEADER,[row])
        samples.append(register({**row,"unit_id":"u"+name},path,"spontaneous"))
        sources[name]=path
    if features:
        samples.extend(features(directory,animals))
    a,s=directory/"animals.csv",directory/"samples.csv"
    csvwrite(a,m.ANIMAL_HEADER,animals.values())
    csvwrite(s,m.SAMPLE_HEADER,samples)
    return m.load_registry(a,s,evidence_label="synthetic"),sources
def freeze(directory,pol,entries,required=None):
    reg,files=setup(directory,pol,entries)
    access=dict(registry=reg,ledger=directory/"ledger",custody=cu.Custody(directory/"custody","trial"))
    sealed=m.SealedSpikeFiles(files)
    keys={}
    for split in sorted(set(e[2] for e in entries)):
        keys[split]=ch.freeze_holdout(**access,split=split,endpoints=pol.endpoints(),
                                    predictions=[ch.Prediction(a.animal_id,k,0) for a in reg.cohort.animals if a.split==split for k in m.SPIKE_UNITS],
                                    uses=(),model_sha256=digest("synthetic-model"),preprocessing_sha256=digest("synthetic-preprocessor"),
                                    measurement_policy=pol,sealed_files=sealed,required_endpoints=required)
    def disclose(split="held_out"):
        obs={e[1]:files[e[1]] for e in entries if e[2]==split}
        return ch.unblind_holdout(**access,split=split,freeze_sha256=keys[split],outcomes=m.SealedSpikeFiles(obs))
    return disclose
def caught(function):
    try:
        value=function()
        return dict(accepted=True),value
    except Exception as err:
        return dict(accepted=False,exc=type(err).__name__,error=str(err),
                    cause=str(err.__cause__) if err.__cause__ else None,traceback=traceback.format_exc()),None
def flags(directory,prefix="held_out"):
    return {k:(directory/"ledger"/f"{prefix}.{k}.json").exists() for k in ("opened","failed","scores","completion")}
def test_format():
    case=OUT/"format"; case.mkdir()
    values=[12.5*k for k in range(1,14401)]
    assert all((b-a)==12.5 for a,b in zip(values,values[1:]))
    a=json.dumps(values,separators=(",",":")); b=json.dumps(values)
    assert json.loads(a)==json.loads(b)
    fields={"compact":a,"standard":b}
    if len(a)<csv.field_size_limit()<len(b):
        for offset in (0,1):
            count=csv.field_size_limit()+offset-len(a)
            fields["limit_plus_"+str(offset)]=a.replace(",",", ",count)
    result={"csv_limit":csv.field_size_limit(),"records":{},"n_spikes":len(values),"hz":80,
            "sampling_rate_hz":20000,"duration_ms":180000,"equivalent_json":True}
    pol=policy(duration=180000)
    for key,field in fields.items():
        assert json.loads(field)==values
        d=case/key
        disclose=freeze(d,pol,[("M1","one","held_out",values,dict(spike_times_ms_json=field))])
        info,score=caught(disclose)
        info.update(json_chars=len(field),files=flags(d),second_attempt=caught(disclose)[0])
        if score:
            info["observed"]={k:v["animals"][0]["observed"] for k,v in score["endpoints"].items()}
            info["required_estimable"]=score["progression"]["required_estimable"]
            assert info["observed"]=={k:80. if k=="firing_rate_hz" else 0 for k in m.SPIKE_UNITS}
        result["records"][key]=info
    write(case/"result.json",result)
    print("Format pairs",[(k,r["json_chars"],r["accepted"],r.get("cause")) for k,r in result["records"].items()],flush=True)
    return result
def version():
    write(OUT/"versions.json",dict(interpreter=sys.executable,version=sys.version,platform=sys.platform,numpy=np.__version__,
          source={mod.__name__:str(Path(mod.__file__).relative_to(ROOT)) for mod in (m,cd,cl,ch,cu,fa,neural)},
          csv_limit=csv.field_size_limit(),threads={k:os.getenv(k) for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS",
          "MKL_NUM_THREADS","NUMEXPR_NUM_THREADS","VECLIB_MAXIMUM_THREADS","BLIS_NUM_THREADS")}))
version()
fmt=test_format()
# Independent integer-clock reference. One millisecond contains 10^18 ticks.
SCALE=10**18
def ticks(x):
    y=Fraction(str(x))*SCALE
    assert y.denominator==1
    return y.numerator
def cv_ref(gaps):
    ng=len(gaps)
    if ng<2: return None
    # sample variance via sum of all unordered squared pair differences
    with localcontext() as ctx:
        ctx.prec=80
        pair_sum=sum((v-u)**2 for j,u in enumerate(gaps) for v in gaps[j+1:])
        return float((Decimal(ng*pair_sum)/((ng-1)*sum(gaps)**2)).sqrt())
def reference(times,pol,change):
    status=change.get("qc_status","valid")
    if status!="valid":
        return {k:(None,status) for k in m.SPIKE_UNITS}
    hz=pol.sampling_rate_hz
    width=ticks(pol.stop_ms)-ticks(pol.start_ms)
    assert width*hz%(1000*SCALE)==0 and width>0
    t=[ticks(x)-ticks(pol.start_ms) for x in times]
    slots=[1+(x*hz-1)//(1000*SCALE) for x in t]
    assert all(0<x<=width for x in t) and len(set(slots))==len(t) and sorted(slots)==slots
    g=[t[j+1]-t[j] for j in range(len(t)-1)]
    pairs=[Fraction(2*abs(g[j]-g[j-1]),g[j]+g[j-1]) for j in range(1,len(g))]
    long=[x for x in g if x>100*SCALE]
    observed=dict(firing_rate_hz=float(Fraction(len(t)*1000*SCALE,width)),isi_cv=cv_ref(g),
                  cv2=float(sum(pairs)/len(pairs)) if pairs else None,
                  long_pause_fraction=len(long)/len(g) if g and width>100*SCALE else None,
                  long_pause_time_fraction=sum(long)/sum(g) if g and width>100*SCALE else None)
    return {k:(v,"measured" if v is not None else "not_estimable" if t else "silent") for k,v in observed.items()}
def independent_median(seq):
    if not seq:return None
    v=sorted(seq)
    return (v[(len(v)-1)//2]+v[len(v)//2])/2
def check_value(a,b):
    if a is None or b is None:
        assert a is b,(a,b)
        return 0.
    assert math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12),(a,b)
    return abs(a-b)
def verify_split(directory,entries,pol,split,score):
    # Score rows are verified against a separately computed per-cell oracle.
    ref={}
    for owner,name,s,times,change in entries:
        if s!=split:continue
        ref.setdefault(owner,{})[name]=reference(times,pol,change)
    deltas=[]
    assert set(score["endpoints"])==set(m.SPIKE_UNITS)
    assert score["biological_validation"] is False and score["verified_origin"] is None
    assert score["algorithm_execution_verified"] is False
    assert score["measurement"]["original_verified_by_program"] is False
    assert score["measurement"]["detector_quality_verified"] is False
    summary={}
    for key,item in score["endpoints"].items():
        assert {a["animal_id"] for a in item["animals"]}==set(ref)
        errors=[]
        for row in item["animals"]:
            owner=row["animal_id"]
            cells={name:values[key] for name,values in ref[owner].items()}
            vals=[v for v,status in cells.values() if status=="measured"]
            obs=independent_median(vals)
            assert len(cells)==row["n_registered_samples"] and len(vals)==row["n_eligible"]
            assert {u["sample_id"]:(u["outcome_status"],u["eligible"]) for u in row["unit_status"]}=={
                n:(status,status=="measured") for n,(_,status) in cells.items()}
            deltas.append(check_value(obs,row["observed"]))
            expected_error=None if obs is None else abs(obs-row["prediction"])
            deltas.append(check_value(expected_error,row["absolute_error"]))
            if expected_error is not None: errors.append(expected_error)
        assert item["n_estimable"]==len(errors)==score["progression"]["n_estimable"][key]
        assert item["n_missing"]==len(ref)-len(errors)
        assert item["n_registered"]==len(ref)
        deltas.append(check_value(sum(errors)/len(errors) if errors else None,item["mae"]))
        summary[key]={"n_estimable":len(errors),"n_registered":len(ref),"mae":item["mae"]}
    required=score["progression"]["policy"]["required_endpoints"]
    assert score["progression"]["required_estimable"]==all(summary[k]["n_estimable"] for k in required)
    ledger=directory/"ledger"
    assert json.loads((ledger/f"{split}.scores.json").read_bytes())==score
    completion=json.loads((ledger/f"{split}.completion.json").read_bytes())
    assert completion["scores_sha256"]==digest((ledger/f"{split}.scores.json").read_bytes())
    return dict(max_abs_difference=max(deltas),comparisons=len(deltas),per_cell_reference=ref,summary=summary,
                required_estimable=score["progression"]["required_estimable"])
def score_cases():
    import random
    rnd=random.Random(3928)
    case=OUT/"scores";case.mkdir()
    rows=[]
    for hz in (8000,20000,25000):
        d=case/str(hz)
        pol=policy(duration=1000,rate=hz,start=125)
        held="held_out"; final="final_confirmatory"
        entries=[
         ("M1","regular",held,[150,250,350,450],{}),
         ("M1","varied",held,[135,200,324,424,505],{}),
         ("M1","double",held,[150,350],{}),
         ("M1","empty",held,[],{}),
         ("M2","one",held,[170],{}),
         ("M3","two",held,[200,300],{}),
         ("M4","silent",held,[],{}),
         ("M5","failed",held,[],dict(qc_status="qc_failed",spike_count="",spike_times_ms_json="")),
         ("M6","intervals",held,[200,300,400+Fraction(1000,hz),500],{}),
         ("M7","rounded",held,["150","250.000000000000001","350","450"],{}),
         ("M8","cross_slot",held,["150","150.000000000000001","260","380"],{}),
         ("M9","exact_end",held,[500,625,750,875,1000,1125],dict(valid_duration_ms="1e3")),
         ("M10","final_ok",final,[135,236,320,420,520],{}),
        ]
        for j in range(16):
            # Independent slots with interpolation in the final quarter or exactly at the slot boundary.
            occupied=sorted(rnd.sample(range(1,hz+1),rnd.randint(3,45)))
            t=[125+Fraction(1000,hz)*(slot-Fraction(rnd.randint(0,1),4)) for slot in occupied]
            entries.append((f"R{j}",f"rand{j}",held,t,{}))
        disclose=freeze(d,pol,entries)
        early,_=caught(lambda:disclose(final))
        assert not early["accepted"] and not flags(d,final)["opened"]
        output={"early_final":early}
        for split in (held,final):
            score=disclose(split)
            output[split]=verify_split(d,entries,pol,split,score)
        write(d/"reference.json",output)
        rows.append(dict(hz=hz,split_comparisons=sum(output[s]["comparisons"] for s in (held,final)),
                         max_error=max(output[s]["max_abs_difference"] for s in (held,final)),cells=len(entries),
                         held=output[held]["summary"]))
    write(case/"summary.json",rows)
    print("Score comparisons",[(row["hz"],row["split_comparisons"],row["max_error"]) for row in rows],flush=True)
    return rows
def negative_cases():
    case=OUT/"negative";case.mkdir()
    tests={
        "same_slot":(["1.002","1.012","300.4"],{}),
        "descending":([80,21,110],{}),
        "repeated":([80,80,110],{}),
        "counter":([80,100,120],dict(spike_count="2")),
        "mixed_cell":([80,100,120],dict(unit_id="different")),
        "detector":([80,100,120],dict(detector_sha256=digest("other-detector"))),
        "duration":([80,100,120],dict(valid_duration_ms="1000.00000000000001")),
        "rate":([80,100,120],dict(sampling_rate_hz="20000.00000000000001")),
        "temperature":([80,100,120],dict(temperature_C="37.00000000000001")),
        "withheld_values":([80,100,120],dict(qc_status="missing")),
        "numeric_string":([80,100,120],dict(spike_times_ms_json='[80,"100",120]')),
        "bool":([80,100,120],dict(spike_times_ms_json='[true,100,120]')),
        "nan":([80,100,120],dict(spike_times_ms_json='[80,NaN,120]')),
    }
    results={}
    for name,(times,change) in tests.items():
        d=case/name
        disclose=freeze(d,policy(),[("M1","outcome","held_out",times,change)])
        info,_=caught(disclose)
        info.update(files=flags(d),retry=caught(disclose)[0])
        assert not info["accepted"] and not info["retry"]["accepted"] and info["files"]==dict(opened=True,failed=True,scores=False,completion=False)
        results[name]=info
    for name,req,pass_final in (("empty_blocks",None,False),("silent_rate_only",["firing_rate_hz"],True)):
        d=case/name
        entries=[("M1","empty","held_out",[],{}),("M2","future","final_confirmatory",[90,180,360],{})]
        disclose=freeze(d,policy(),entries,required=req)
        held=disclose()
        info,future=caught(lambda:disclose("final_confirmatory"))
        assert info["accepted"]==pass_final==held["progression"]["required_estimable"]
        assert flags(d,"final_confirmatory")["opened"]==pass_final
        results[name]=dict(held_progression=held["progression"],final=info,final_flags=flags(d,"final_confirmatory"))
    write(case/"result.json",results)
    print("Negative controls",len(tests),"plus two coverage controls",flush=True)
    return results
scores=score_cases()
negative=negative_cases()
def conditional_cases():
    case=OUT/"conditional"; case.mkdir()
    summary={}
    for variant,sampled,expected in (
          ("raw",True,True),("uniform_numeric_format",True,True),("mixed_numeric_format",True,False),
          ("summary",False,True),("summary_other_charge",False,True),("raw_other_charge",True,False),
          ("raw_wrong_count",True,False),("raw_truncated",True,False),("raw_shifted_clock",True,False),
          ("raw_mismatched_metadata",True,False),("summary_mismatched_clock",False,False),
          ("summary_rate_conflict",False,False),("summary_zero_iei",False,False)):
        d=case/variant
        pol=policy(duration=1000,rate=20000)
        channel=cd.Channel("EPSC",("event_rate","mean_abs_charge","mean_abs_peak","iei_cv"),
                           100,-70,sampling_rate_hz=10000)
        rule=cl.ClampRule("EPSC",-1,0,5.1,4,2,3,20,.2,1,digest("synthetic-filter"))
        rules=[rule] if sampled else []
        blob=cl.preprocessing_bytes([channel],rules) if sampled else cl.summary_preprocessing_bytes()
        artifacts={k:("synthetic-"+k).encode() for k in cd.ALGORITHMS}
        artifacts["preprocessing_sha256"]=blob
        hashes={k:digest(v) for k,v in artifacts.items()}
        files={}; originals={}
        # Baseline median 0.3 pA. Width-one run [8,9) is discarded.
        # Peak indices are 6,10,21; retained start intervals are exactly 5 and 11 indices.
        pat={5:-4.8,6:-6.2,8:-4.8,10:-5.3,11:-5.3,12:-5.3,21:-6.8,22:-5.8}
        signals=[.2,.2,.4,.4]+[pat.get(i,.3) for i in range(1000)]
        truevals=dict(event_rate=30.,mean_abs_charge=float(Fraction(416,10)/30000),
                      mean_abs_peak=6.4,iei_cv=cv_ref([5,11]))
        def stage_features(directory,animals):
            prefix=base("M1","feature","held_out")
            prefix.update(recording_mode="voltage_clamp",component="EPSC",duration_ms=100,sampling_rate_hz=10000)
            raw=dict(prefix,schema="clamp-sample-export/1",temperature_C=34,sign_convention="outward_positive",
                     current_unit="pA",time_unit="ms",offline_filter="none",acquisition_filter_sha256=rule.acquisition_filter_sha256,
                     sample_index=list(range(-4,1000)),current_pA=signals,command_mV=-66,junction_mV=4,reversal_mV=0,
                     series_before_MOhm=10,series_after_MOhm=10,compensated=False,space_clamp_review="qualified")
            if variant=="raw_truncated": raw["sample_index"].pop()
            if variant=="raw_shifted_clock": raw["sampling_rate_hz"]=20000
            if variant=="raw_mismatched_metadata": raw["temperature_C"]=35
            if sampled:
                orig=d/"feature.json"
                write(orig,raw)
                originals["feature"]=orig
                original=digest(orig.read_bytes())
            else: original=digest("synthetic-original-not-staged")
            fields=dict(prefix,holding_mV=-70,event_count=3,iei_sd="sample",original_sha256=original,
                        preprocessing_sha256=hashes["preprocessing_sha256"])
            vals={**truevals,"event_rate":"30.00000001"}
            if variant.endswith("other_charge"): vals["mean_abs_charge"]=0.21
            if variant=="raw_wrong_count": fields.update(event_count=4); vals.update(event_rate=40)
            if variant=="summary_rate_conflict": vals.update(event_rate=39.9)
            if variant=="summary_zero_iei": fields.update(event_count=2); vals.update(event_rate=20)
            if variant=="summary_mismatched_clock": fields.update(sampling_rate_hz="10000.00000000000001")
            if variant=="uniform_numeric_format": fields.update(duration_ms="1e2")
            rows=[dict(fields,feature=key,unit=channel.units[key],value=v) for key,v in vals.items()]
            if variant=="mixed_numeric_format": rows[1]["duration_ms"]="1e2"
            path=d/"feature.csv"
            csvwrite(path,cd.FEATURE_HEADER,rows)
            files["feature"]=path
            return [register(fields,path,"synaptic_summary")]
        entries=[("M1","target","held_out",["20","120","220.05","320","420","650"],{})]
        registry,outcomes=setup(d,pol,entries,stage_features)
        (d/"preprocess.json").write_bytes(blob)
        custody=cu.Custody(d/"private","study")
        args=dict(registry=registry,ledger=d/"ledger",custody=custody)
        plan=cd.freeze_inputs(**args,measurement_policy=pol,channels=[channel],
                             endpoint_names=tuple(m.SPIKE_UNITS),uses=[],feature_files=files,outcome_files=outcomes,
                             seed=13,clamp_files=originals if sampled else None,clamp_rules=rules,**hashes)
        def release():
            return cd.issue_inputs(**args,plan_sha256=plan,files=files,clamp_files=originals if sampled else None)
        result,packet=caught(release)
        private=custody.location
        result["receipts"]={name:(private/name).exists() for name in
                            (cd.ACCESS,cd.ISSUED,cl.AUDIT,"inputs.failed.json")}
        result["retry"]=caught(release)[0]
        assert not result["retry"]["accepted"]
        assert result["accepted"]==expected,(variant,result)
        assert result["receipts"][cd.ISSUED]==expected
        assert result["receipts"]["inputs.failed.json"]!=expected
        assert not flags(d)["opened"]
        if expected:
            write(d/"packet.json",packet)
            level={"EPSC":"sampled_clamp_recomputed" if sampled else "summary_only"}
            assert packet["input_verification"]==level
            assert packet["biological_validation"] is False and packet["verified_origin"] is None
            assert packet["algorithm_execution_verified"] is False
            anon=next(iter(packet["rows"].values()))
            reference_vals={**truevals}
            if variant=="summary_other_charge": reference_vals.update(mean_abs_charge=.21)
            deviations={k:check_value(anon["EPSC."+k],v) for k,v in reference_vals.items()}
            result.update(values=anon,abs_errors=deviations,input_verification=level)
            if sampled:
                audit=json.loads((private/cl.AUDIT).read_bytes())
                assert audit["verified_acquisition"] is False and audit["biological_validation"] is False
                single=audit["recordings"]["feature"]
                assert [(r["start_index"],r["stop_index"],r["first_peak_index"]) for r in single["events"]]==[(5,7,6),(10,13,10),(21,23,21)]
                assert single["discarded_short"]==[dict(start_index=8,stop_index=9)]
                assert single["analysis_samples"]==1000 and single["event_count"]==3
                assert single["space_clamp_verified"] is False and single["full_event_area_verified"] is False
            else:
                assert not (private/cl.AUDIT).exists()
                assert json.loads(blob)["raw_detection_verified"] is False
            # Fixed, deliberately simple arithmetic response. No model or network execution.
            predictions={token:{k:(row["EPSC.event_rate"] if k=="firing_rate_hz" else 0.) for k in m.SPIKE_UNITS}
                         for token,row in packet["rows"].items()}
            response=cd.prediction_response(packet,predictions,artifacts=artifacts)
            write(d/"response.json",response)
            keys=cd.seal_predictions(**args,plan_sha256=plan,response=response)
            assert not flags(d)["opened"]
            score=ch.unblind_holdout(**args,split="held_out",freeze_sha256=keys["held_out"],outcomes=m.SealedSpikeFiles(outcomes))
            assert score["input_verification"]==level
            assert score["endpoints"]["firing_rate_hz"]["animals"][0]["prediction"]==30.
            result["scores"]=verify_split(d,entries,pol,"held_out",score)
        summary[variant]=result
        write(d/"trace.json",result)
    write(case/"summary.json",summary)
    print("Conditional",[ (k,r["accepted"],r.get("error")) for k,r in summary.items()],flush=True)
    return summary
conditional=conditional_cases()
assert neural._library.cache_info().currsize==0
write(OUT/"overview.json",dict(format_pairs={k:dict(accepted=v["accepted"],length=v["json_chars"],files=v["files"],reason=v.get("cause"))
     for k,v in fmt["records"].items()},numeric_comparisons=sum(r["split_comparisons"] for r in scores),
     maximum_abs_error=max(r["max_error"] for r in scores),negative_controls=len(negative)-2,
     coverage_controls=2,network_called=False,synthetic_only=True,
     conditional={k:dict(accepted=v["accepted"],message=v.get("error")) for k,v in conditional.items()}))
