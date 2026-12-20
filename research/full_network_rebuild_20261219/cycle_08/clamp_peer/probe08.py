"""Independent synthetic-only custody probes. No production data, model or project fixtures."""
from dataclasses import replace
from fractions import Fraction as Q
from hashlib import sha256
import csv,json,math,sys
from pathlib import Path
from dn_sca_tus.full_network.clamp import ClampRule,detect,preprocessing_bytes
from dn_sca_tus.full_network.conditional import Channel,FEATURE_HEADER,freeze_inputs,issue_inputs,prediction_response,seal_predictions
from dn_sca_tus.full_network.cohort import unblind_holdout
from dn_sca_tus.full_network.custody import Custody
from dn_sca_tus.full_network.measurements import load_registry,SpikePolicy,ANIMAL_HEADER,SAMPLE_HEADER,SPIKE_HEADER,SealedSpikeFiles

out=Path(sys.argv[1]).resolve()
out.mkdir()
res={}
def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=2))
def h(x):
    return sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def write_csv(path,fields,rows):
    with path.open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
def check(key,obj):
    res[key]=obj
    save(out/"findings.json",res)
    print(key,json.dumps(obj,sort_keys=True),flush=True)
def expect_reject(f):
    try: f()
    except ValueError as e: return str(e)
    raise AssertionError("accepted when rejection expected")
def rule(sign=-1):
    return ClampRule("EPSC" if sign<0 else "IPSC",sign,0 if sign<0 else -75,10,4,2,2,15,.2,1,h("nominal filter"))
def arithmetic():
    results=[]
    for sign in (-1,1):
        r=rule(sign)
        # Zero-indexed support [0,2), [4,6), [10,12), and nonzero subthreshold tails.
        shape=[10,10,7,0,20,30,6,4,0,0,12,12,0]
        y=detect([3]*4+[3+sign*v for v in shape],r,2000)
        expected=[(0,2,0,20),(4,6,5,50),(10,12,10,24)]
        assert y["event_count"]==len(expected)
        for (a,b,p,ampsum),ev in zip(expected,y["events"]):
            assert (a,b,p)==(ev["start_index"],ev["stop_index"],ev["first_peak_index"])
            assert ev["signed_pA_ms"]==float(sign*Q(ampsum,2)) and ev["absolute_pC"]==float(Q(ampsum,2000))
            assert ev["peak_pA"]==sign*shape[p] and ev["stop_ms"]==b/2
        assert abs(y["features"]["iei_cv"]-math.sqrt(2)/5)<1e-15
        assert y["features"]["event_rate"]==6000/13
        assert y["signed_total_centered_pA_ms"]==sign*sum(shape)/2
        assert not y["full_event_area_verified"]
        def detect_shape(z): return detect([0]*4+[v*sign for v in z],r,2000)
        assert detect_shape([0,10,0])["discarded_short"]==[{"start_index":1,"stop_index":2}]
        assert detect_shape([0,0,0])["features"]==dict(event_rate=0.,mean_abs_charge=None,mean_abs_peak=None,iei_cv=None)
        results.append(dict(polarity=sign,pC=[e["absolute_pC"] for e in y["events"]],
             signed_total_centered_pA_ms=y["signed_total_centered_pA_ms"],features=y["features"],
             gap_reject=expect_reject(lambda:detect_shape([10,10,0,10,10,0])),
             end_reject=expect_reject(lambda:detect_shape([0,0,10,10]))))
    check("arithmetic",results)
    equality=detect([16.4]*4+[16.4,6.4,6.4],rule(),1000)
    assert equality["event_count"]==0 and Q("16.4")-Q("6.4")==10
    check("threshold_right_boundary",dict(exact_difference=10,binary_difference=16.4-6.4,
          expected="reject right-censored event",actual=equality["features"]))

# A monitor for custody-side data accesses. This does not intercept reads or change project code.
track={}
reads=[]
def observe(event,args):
    if event=="open" and type(args[0]) is str and args[0] in track:
        reads.append(track[args[0]])
sys.addaudithook(observe)
def trace(b=0,amp=20,k=1):
    v=[float(b)]*14
    for p in [1,5][:k]:
        v[p+4:p+6]=[float(Q(str(b))-Q(str(amp)))]*2
    return v
def make(name, specs, *, features=("event_rate",), hold=-60, command=None,junction=0,series=(10,10),
         edits=None, summary_mode=False, swap=False, endpoints=("firing_rate_hz",)):
    folder=out/name
    folder.mkdir()
    c=Channel("EPSC",features,10,hold,sampling_rate_hz=1000)
    r=rule()
    policy=SpikePolicy("synthetic","Lat","left","glutamatergic","cell_attached",33,35,0,1000,h("outcome detector"),1000)
    artifacts={}
    for key,val in (("code",b"synthetic arithmetic"),("model",b"no model"),("parameters",b"empty"),
                    ("preprocessing",preprocessing_bytes((c,),(r,)))):
        path=folder/(key+".dat")
        path.write_bytes(val)
        artifacts[key+"_sha256"]=path
    pins={k:h(v.read_bytes()) for k,v in artifacts.items()}
    people=[]; samples=[]; features_files={}; originals={}; outcomes={}
    for i,spec in enumerate(specs):
        owner=f"animal{i}"
        split=spec.get("split","held_out")
        cond=spec.get("condition","H_sham")
        people.append(dict(animal_id=owner,litter_id=f"litter{i}",batch_id="b",split=split,condition=cond,
                           evidence_label="synthetic",aliases_json="[]"))
        for j,e in enumerate([*spec["cells"],None]):
            sid=f"r{i}_{j}"
            raw_id=f"u{j}"
            identity="confirmed" if e is not None else spec.get("identity","confirmed")
            meta=dict(sample_id=sid,unit_id=raw_id,animal_id=owner,evidence_label="synthetic",
                      preparation="synthetic",identity_status=identity)
            base=dict(**meta,split=split,condition=cond,nucleus="Lat",laterality="left",cell_class="glutamatergic",temperature_C=34)
            fn=folder/(sid+".csv")
            if e is not None:
                mod,component=c.pair
                raw=dict(**base,schema="clamp-sample-export/1",recording_mode="voltage_clamp",component="EPSC",
                         duration_ms=10,sampling_rate_hz=1000,sample_index=list(range(-4,10)),current_pA=e["values"],
                         current_unit="pA",time_unit="ms",sign_convention="outward_positive",
                         command_mV=(hold if command is None else command),junction_mV=junction,reversal_mV=0,
                         series_before_MOhm=series[0],series_after_MOhm=series[1],compensated=False,space_clamp_review="qualified",
                         acquisition_filter_sha256=r.acquisition_filter_sha256,offline_filter="none")
                if edits: edits(i,j,raw)
                path=folder/(sid+".json")
                save(path,raw)
                originals[sid]=path
                original=h(path.read_bytes())
                rows=[]
                for f in features:
                    val={"event_rate":100*e["n"],"mean_abs_peak":20,"mean_abs_charge":.04}[f]
                    rows.append(dict(**base,recording_mode="voltage_clamp",component="EPSC",holding_mV=hold,
                                     duration_ms=10,sampling_rate_hz=1000,event_count=e["n"],iei_sd="sample",
                                     original_sha256=original,preprocessing_sha256=pins["preprocessing_sha256"],feature=f,unit=c.units[f],value=val))
                write_csv(fn,FEATURE_HEADER,rows)
                features_files[sid]=fn
            else:
                mod,component="spontaneous",""
                original=h("outcome source "+sid)
                status=spec.get("qc","valid")
                times=spec.get("times",[10,110,210])
                row=dict(**base,recording_mode="cell_attached",start_ms=0,stop_ms=1000,time_unit="ms",
                         sampling_rate_hz=1000,valid_duration_ms=1000 if status=="valid" else "",
                         detector_sha256=policy.detector_sha256,original_sha256=original,qc_status=status,
                         spike_count=len(times) if status=="valid" else "",spike_times_ms_json=json.dumps(times) if status=="valid" else "")
                write_csv(fn,SPIKE_HEADER,[row])
                outcomes.setdefault(split,{})[sid]=fn
            samples.append(dict(**meta,component=component,modality=mod,original_sha256=original,source_sha256=h(fn.read_bytes())))
    write_csv(folder/"animals.csv",ANIMAL_HEADER,people)
    write_csv(folder/"samples.csv",SAMPLE_HEADER,samples)
    reg=load_registry(folder/"animals.csv",folder/"samples.csv",evidence_label="synthetic")
    shared=dict(ledger=folder/"ledger",custody=Custody(folder/"custodian","test"))
    if swap:
        a,b=outcomes["held_out"],outcomes["final_confirmatory"]
        k1,k2=next(iter(a)),next(iter(b))
        a[k1],b[k2]=b[k2],a[k1]
    for paths in outcomes.values():
        for fn in paths.values(): track[str(fn)]=name+"/"+fn.name
    opts=dict(measurement_policy=policy,channels=(c,),endpoint_names=endpoints,uses=(),seed=77,feature_files=features_files,
              outcome_files={k:v for sub in outcomes.values() for k,v in sub.items()},**pins)
    if not summary_mode: opts.update(clamp_files=originals,clamp_rules=(r,))
    key=freeze_inputs(reg,**shared,**opts)
    class F:
        def release(self):
            packet=issue_inputs(reg,**shared,plan_sha256=key,files=features_files,clamp_files=opts.get("clamp_files"))
            save(folder/"packet.json",packet)
            self.packet=packet
            issue=json.loads((self.private/"inputs.issued.json").read_bytes())
            self.assigned={owner:packet["rows"][t] for t,owner in issue["mapping"].items()}
            return self
        def bind(self):
            predictions={t:{f:(v["EPSC.event_rate"] if f=="firing_rate_hz" else 0.) for f in endpoints}
                         for t,v in self.packet["rows"].items()}
            resp=prediction_response(self.packet,predictions,artifacts=artifacts)
            save(folder/"response.json",resp)
            self.keys=seal_predictions(reg,**shared,plan_sha256=key,response=resp)
            return self
        def open(self,split):
            return unblind_holdout(reg,**shared,split=split,freeze_sha256=self.keys[split],
                                   outcomes=SealedSpikeFiles(outcomes[split]))
    obj=F()
    obj.private=shared["custody"].location
    obj.folder=folder
    obj.reg=reg
    return obj
def unit(b=0,amp=20,k=1,n=None):
    return dict(values=trace(b,amp,k),n=k if n is None else n)
def mouse(*cells,**kwargs):return dict(cells=list(cells or [unit()]),**kwargs)
def main():
    arithmetic()
    # Same physical amplitudes, literals differ only by additive DC offset.
    f=make("equal_offset",[mouse(unit(16,10)),mouse(unit(16.4,10,n=0),condition="D_TUS")]).release().bind()
    rates={o:r["EPSC.event_rate"] for o,r in f.assigned.items()}
    assert rates=={"animal0":100.,"animal1":0.}
    assert not reads
    check("equal_offset",dict(exact_pA=10,expected_rate_Hz=100,released_Hz=rates,reads_before_scoring=list(reads)))
    fail=make("equal_threshold_correct_summary",[mouse(unit(16.4,10,n=1))])
    err=expect_reject(fail.release)
    assert (fail.private/"inputs.failed.json").exists()
    check("equal_threshold_correct_summary",dict(failure=err,retry=expect_reject(fail.release)))
    tail=make("offset_tail",[mouse(unit(-50)),mouse(unit(-49.9),condition="D_TUS")],
              features=("event_rate","mean_abs_peak","mean_abs_charge")).release()
    assert tail.assigned["animal0"]["EPSC.mean_abs_peak"]!=tail.assigned["animal1"]["EPSC.mean_abs_peak"]
    check("offset_tail",tail.assigned)
    # The artifact preimage in registered files is identical with and without raw verification.
    mismatch=make("wrong_count_strict",[mouse(unit(n=2))])
    denied=expect_reject(mismatch.release)
    weaker=make("wrong_count_summary",[mouse(unit(n=2))],summary_mode=True).release().bind()
    assert mismatch.reg.sha256==weaker.reg.sha256
    assert weaker.packet["schema"]==f.packet["schema"] and weaker.packet["artifacts"]==f.packet["artifacts"]
    check("optional_summary_route",dict(verified_rejection=denied,same_registry=True,same_packet_schema=True,same_artifacts=True,
          released=weaker.assigned,clamp_audit_present=(weaker.private/"inputs.clamp.json").exists()))
    # Raw export identity differs, sampled content repeated across cells and splits.
    d=make("repeated_signal",[mouse(unit(),unit(k=2),unit()),mouse(unit(),split="final_confirmatory")]).release().bind()
    rr=[json.loads((d.folder/(sid+".json")).read_bytes()) for sid in ("r0_0","r0_2","r1_0")]
    names=[s for s in rr[0] if rr[0][s]!=rr[1][s]]
    assert set(names)=={"sample_id","unit_id"}
    assert len({json.dumps(r["current_pA"]) for r in rr})==1
    assert len({d.reg.resolve(s).original_sha256 for s in ("r0_0","r0_2","r1_0")})==3
    assert d.assigned["animal0"]["EPSC.event_rate"]==100
    repeated=list(d.reg.samples)
    repeated[2]=replace(repeated[2],original_sha256=repeated[0].original_sha256)
    blocked=expect_reject(lambda:d.reg.cohort.register(repeated))
    check("repeated_signal",dict(within_mouse_changed_fields=names,registered_original_digests=3,
          unique_waveforms_among_repeats=1,first_two_median_Hz=150,after_relabelled_repeat_Hz=d.assigned["animal0"]["EPSC.event_rate"],
          same_digest_control=blocked))
    # Both held outcomes are technical failures. Final is valid silence.
    m=make("missing_first",[mouse(unit(1),qc="not_collected"),mouse(unit(2),identity="uncertain",qc="qc_failed"),
        mouse(unit(3),split="final_confirmatory",times=[])],endpoints=("firing_rate_hz","isi_cv")).release().bind()
    premature=expect_reject(lambda:m.open("final_confirmatory"))
    assert not reads
    a=m.open("held_out")
    b=m.open("final_confirmatory")
    assert all(row["n_estimable"]==0 and row["mae"] is None for row in a["endpoints"].values())
    assert b["endpoints"]["firing_rate_hz"]["mae"]==100 and b["endpoints"]["isi_cv"]["mae"] is None
    check("missing_first",dict(inverted_order_control=premature,held_estimable={k:v["n_estimable"] for k,v in a["endpoints"].items()},
         held_rate_reasons=[p["missing_reasons"] for p in a["endpoints"]["firing_rate_hz"]["animals"]],
         final_opened=True,final_silence_Hz=b["endpoints"]["firing_rate_hz"]["animals"][0]["observed"],
         final_silence_cv=b["endpoints"]["isi_cv"]["animals"][0]["observed"],reads=list(reads)))
    # A metadata-only registration can pin a wrong source before first access.
    reads.clear()
    s=make("initial_swap",[mouse(unit(1)),mouse(unit(2),split="final_confirmatory")],swap=True).release().bind()
    assert not reads
    failure=expect_reject(lambda:s.open("held_out"))
    assert reads==["initial_swap/r1_1.csv"] and (s.private/"held_out.failed.json").exists()
    assert not (s.private/"final_confirmatory.opened.json").exists()
    check("initial_swap",dict(requested="held_out",opened=list(reads),failure=failure,
          held_spent=True,final_open_receipt=False,final_blocked=expect_reject(lambda:s.open("final_confirmatory"))))
    for key,opts in [("voltage_boundary",dict(hold=-60.2,command=-59.9,junction=.3)),
                     ("series_boundary",dict(series=(8.1,9.72)))]:
        z=make(key,[mouse()],**opts)
        outcome=expect_reject(z.release)
        assert (z.private/"inputs.failed.json").exists()
        check(key,dict(parameters=opts,failure=outcome,retry=expect_reject(z.release)))
    assert Q("-59.9")-Q("0.3")==Q("-60.2") and (Q("9.72")-Q("8.1"))/Q("8.1")==Q("0.2")
    v=make("driving_margin",[mouse()],hold=-.1).release()
    audit=json.loads((v.private/"inputs.clamp.json").read_bytes())["recordings"]["r0_0"]
    assert audit["max_uncompensated_error_mV"]==.2 and audit["driving_force_mV"]==-.1
    check("driving_margin",dict(drive_mV=audit["driving_force_mV"],error_bound_mV=audit["max_uncompensated_error_mV"],
        released=v.assigned,space_clamp_verified=audit["space_clamp_verified"]))
    u=make("wrong_unit",[mouse()],edits=lambda i,j,raw:raw.update(current_unit="nA"))
    check("wrong_unit_control",dict(error=expect_reject(u.release)))
    assert (u.private/"inputs.failed.json").exists() and not (u.private/"inputs.issued.json").exists()
    print("ALL OBSERVATIONS REPRODUCED. SYNTHETIC ONLY.")
if __name__=="__main__":main()
