"""Standalone tests for db8fef56. All bytes and subjects are synthetic."""
import csv, hashlib, json, math, sys, tempfile
from pathlib import Path
from dataclasses import replace
import numpy as np
from dn_sca_tus.full_network import (CurrentDrive, FullNetworkRunner, NetworkState,
    build_default_manifest, four_network_exchange_raw, load_current_waveform,
    load_synaptic_events, make_synthetic_waveform, replay_current, summarize_synaptic_events,
    synthesize_events)
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample, unblind_holdout
from dn_sca_tus.full_network.conditional import (ALGORITHMS, FEATURE_HEADER, Channel, freeze_inputs,
    issue_inputs, prediction_response, seal_predictions)
from dn_sca_tus.full_network.custody import Custody
from dn_sca_tus.full_network.measurements import SPIKE_HEADER, SealedSpikeFiles, SpikePolicy
from dn_sca_tus.full_network.replay import WAVEFORM_COLUMNS

def digest(x):
    return hashlib.sha256(x if isinstance(x,bytes) else x.encode()).hexdigest()

def write_csv(path, fields, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return digest(path.read_bytes())

def expected_fail(fn):
    try:
        fn()
    except ValueError as e:
        return str(e)
    raise AssertionError("unexpected admission")

def conditional(work, variant):
    base = work / variant
    base.mkdir()
    art = {a:base/a for a in ALGORITHMS}
    for k,p in art.items():
        p.write_text("synthetic: "+("threshold 10 pA, outward positive" if k=="preprocessing_sha256" else k))
    hashes = {k:digest(p.read_bytes()) for k,p in art.items()}
    prep = hashes["preprocessing_sha256"]
    detector = digest("synthetic spontaneous detector")
    policy = SpikePolicy("synthetic","Lat","left","glutamatergic","cell_attached",30.,34.,0.,1000.,detector,10000.)
    channels=(Channel("EPSC",("event_rate",),1000.,-60.,sampling_rate_hz=10000.),
              Channel("IPSC",("mean_abs_charge",),1000.,0.,sampling_rate_hz=10000.))
    people, samples, features, outcomes, originals = [], [], {}, {}, []
    for i in range(4):
        owner=f"test-{i}"
        split=("held_out","final_confirmatory")[i//2]
        group=("H_sham","D_TUS")[i%2]
        people.append(Animal(owner,f"litter-{i}",split,group,"batch",aliases=(f"alias-{i}",)))
        for j,component in enumerate(("EPSC","IPSC","")):
            sid=f"case-{i}-{j}"
            unit=f"cell-{j}"
            if variant=="same_cell" and j==2:
                unit="ＣＥＬＬ-０"
            mode=("synaptic_summary" if component else "spontaneous")
            path=base/(sid+".csv")
            # Each sample has an independent file and stable original digest across variants.
            raw=np.zeros(10000,dtype="<f8")
            if component:
                raw[1000:1010]=20
                raw[4000:4010]=35
                if component=="EPSC":
                    raw*=-1
            else:
                raw[1000]=1
            original=digest((sid+"\n").encode()+raw.tobytes())
            originals.append(original)
            common=dict(sample_id=sid,animal_id=f"alias-{i}",unit_id=unit,split=split,condition=group,
                        evidence_label="synthetic",preparation="synthetic",identity_status="confirmed",
                        nucleus="Lat",laterality="left",cell_class="glutamatergic",temperature_C=32.,
                        sampling_rate_hz=10000.,original_sha256=original)
            if component:
                threshold=30 if variant=="threshold" and j==0 and i%2 else 10
                n=int(np.sum(np.diff((np.abs(raw)>=threshold).astype(int))==1))
                value=float(n) if j==0 else float(np.abs(raw).sum()*.1/1000/n)
                if j==0 and i%2 and variant in {"residual","large_residual"}:
                    value += (5e-9 if variant=="residual" else 2e-8)
                if j==1 and variant=="scale":
                    value *= 1000.
                key=channels[j].features[0]
                unit_label=channels[j].units[key]
                if variant=="wrong_unit" and j==1:
                    unit_label="pA_ms"
                row=dict(**common,recording_mode="voltage_clamp",component=component,
                         holding_mV=channels[j].holding_mV,duration_ms=1000.,event_count=n,
                         iei_sd="sample",preprocessing_sha256=(digest("other") if variant=="bad_pre" else prep),
                         feature=key,unit=unit_label,value=value)
                features[sid]=path
                source=write_csv(path,FEATURE_HEADER,[row])
            else:
                row=dict(**common,recording_mode="cell_attached",start_ms=0.,stop_ms=1000.,time_unit="ms",
                         valid_duration_ms=1000.,detector_sha256=detector,qc_status="valid",
                         spike_count=1,spike_times_ms_json="[100.0]")
                outcomes.setdefault(split,{})[sid]=path
                source=write_csv(path,SPIKE_HEADER,[row])
            samples.append(Sample(sid,owner,mode,"synthetic",source,"confirmed","synthetic",
                                  unit,component or None,original))
    if variant=="shared_original":
        samples[2]=replace(samples[2],original_sha256=samples[0].original_sha256)
    reg=Cohort(tuple(people)).register(samples)
    shared=dict(ledger=base/"ledger",custody=Custody(base/"custody","synthetic"))
    plan=freeze_inputs(reg,**shared,measurement_policy=policy,channels=channels,
            endpoint_names=("firing_rate_hz",),uses=(),feature_files=features,
            outcome_files={k:v for items in outcomes.values() for k,v in items.items()},seed=22,**hashes)
    packet=issue_inputs(reg,**shared,files=features,plan_sha256=plan)
    assert all(s not in json.dumps(packet) for s in ("D_TUS","H_sham","held_out","test-","alias-"))
    # Toy deterministic operation to show a change downstream, never a network prediction.
    predictions={t:{"firing_rate_hz":v["EPSC.event_rate"]} for t,v in packet["rows"].items()}
    response=prediction_response(packet,predictions,artifacts=art)
    keys=seal_predictions(reg,**shared,plan_sha256=plan,response=response)
    error=[]; diagnostic=[]
    for sp in ("held_out","final_confirmatory"):
        report=unblind_holdout(reg,**shared,split=sp,freeze_sha256=keys[sp],
                               outcomes=SealedSpikeFiles(outcomes[sp]))
        assert not report["biological_validation"] and not report["algorithm_execution_verified"]
        scores=report["endpoints"]["firing_rate_hz"]
        error.append(scores["mae"])
        diagnostic.extend((a["condition"],a["prediction"]) for a in scores["animals"])
    return dict(epsc_hz=sorted(r["EPSC.event_rate"] for r in packet["rows"].values()),
                ipsc_pC=sorted(r["IPSC.mean_abs_charge"] for r in packet["rows"].values()),
                post_disclosure_group_and_toy_prediction=diagnostic,mae_hz=error,
                declared_preprocessing=prep,originals_digest=digest(json.dumps(originals)),
                explicit_identifiers_in_packet=False,algorithm_execution_verified=False)

def cases(work):
    out={k:conditional(work,k) for k in ("ok","residual","threshold","scale")}
    assert len({s["originals_digest"] for s in out.values()})==1
    assert len({s["declared_preprocessing"] for s in out.values()})==1
    assert out["ok"]["mae_hz"]==[1.,1.] and out["threshold"]["mae_hz"]==[.5,.5]
    assert out["residual"]["epsc_hz"]==[2.,2.,2.000000005,2.000000005]
    assert out["scale"]["ipsc_pC"]==[27.5]*4
    out["rejected"]={k:expected_fail(lambda:conditional(work,k)) for k in
                      ("same_cell","shared_original","large_residual","wrong_unit","bad_pre")}
    return out

if __name__=="__main__" and sys.argv[1:]==["conditional"]:
    with tempfile.TemporaryDirectory() as d:
        print(json.dumps(cases(Path(d)),indent=2,allow_nan=False))

def event_test(root):
    path=root/"events.csv"
    one=dict(animal_id="m",cell_id="c",recording_id="rec",event_time_ms=.1,peak_pA=30.,
             rise_ms=.2,decay_ms=2.,receptor="EPSC",evidence_label="synthetic",condition="D_sham",
             split="train",record_start_ms=0.,record_stop_ms=1.)
    def table(row):
        write_csv(path,tuple(row),[row])
        return load_synaptic_events(path,source_kind="synthetic",evidence_label="synthetic",
                                    animal_splits={"m":"train"})
    def synth(t,d):
        return synthesize_events(t,animal_splits={"m":"train"},sample_interval_ms=.01,
                                duration_ms=d,holding_mV=-60.,polarity=-1)
    t=table(one)
    short,long=synth(t,1),synth(t,5)
    assert np.array_equal(short.current_pA,long.current_pA[:100])
    normal=summarize_synaptic_events(t)["rows"][0]
    zero=table(dict(one,peak_pA=0.))
    return dict(record_stop_ms=one["record_stop_ms"],recorded_frequency_hz=normal["event_frequency_hz"],
        proxy_pA_ms=normal["charge_proxy_pA_ms"],short_pA_ms=short.charge_pA_ms,
        extended_pA_ms=long.charge_pA_ms,extended_stop_ms=long.record_stop_ms,
        outside_original_pA_ms=math.fsum(long.current_pA[100:])*.01,
        zero_amplitude_hz=summarize_synaptic_events(zero)["rows"][0]["event_frequency_hz"],
        zero_amplitude_pA_ms=synth(zero,1).charge_pA_ms,
        negative_rejected=expected_fail(lambda:table(dict(one,peak_pA=-1.))),
        at_stop_rejected=expected_fail(lambda:table(dict(one,event_time_ms=1.))))

def exchange(root):
    people=[]; samples=[]; paths=[]
    for i,split in enumerate(("train","calibration")):
        owner=f"engineering-{i}"
        people.append(Animal(owner,f"litter-{i}",split,"D_sham","batch"))
        # Synthetic engineering records only. Registered source requires a non-synthetic
        # preparation label, so use the engineering evidence type and synthetic bytes.
        common=dict(animal_id=owner,cell_id="Ｃ１",recording_id="rec",receptor="EPSC",
                    condition="D_sham",split=split,evidence_label="engineering",
                    preparation="ex_vivo",identity_status="confirmed",clamp_mode="voltage_clamp",
                    holding_mV=-60.,sign_convention="outward_positive",record_start_ms=0.,
                    record_stop_ms=20.,sample_interval_ms=.1)
        path=root/(owner+".csv")
        amp=-300*i
        rows=[dict(**common,time_ms=k/10.,current_pA=amp-(35 if 50<=k<70 else 0)) for k in range(200)]
        sha=write_csv(path,WAVEFORM_COLUMNS,rows)
        samples.append(Sample(f"s{i}",owner,"synaptic_current","ex_vivo",sha,
                              "confirmed","engineering","c1","EPSC"))
        paths.append(path)
    reg=Cohort(tuple(people),"engineering").register(samples)
    drives=[]
    for i,path in enumerate(paths):
        w=load_current_waveform(path,registry=reg,sample_id=f"s{i}")
        r=replay_current(w,dt_ms=.1,duration_ms=20.)
        drives.append(CurrentDrive(r,"Lat_E_L",0,registry=reg,sample_id=f"s{i}"))
    result,raws=four_network_exchange_raw(build_default_manifest(),duration_ms=20.5,
         disease_input=NetworkState("reference",{}, {},current_drive=drives[0]),
         tus_input=NetworkState("alternative",{}, {},current_drive=drives[1]),
         disease_intrinsic={},tus_intrinsic={},record_inputs=False)
    out=dict(readouts=result.readouts,delta_input=result.delta_input,delta_intrinsic=result.delta_intrinsic,
             interaction=result.interaction,biological_validation=result.biological_validation,states={})
    for name,receipt in result.state_receipts.items():
        info=receipt["waveform_drive"]
        rec=info["recording"]
        out["states"][name]=dict(animal=rec["animal_id"],split=rec["split"],condition=receipt["condition"],
                target_spikes=int(np.sum(raws[name]["spike_ids"]==info["gid"])),
                signed_pC=rec["charge_pC"],cell_raw=rec["cell_id"],cell_registered="c1",
                baseline_subtracted=rec["baseline_subtracted"],route=receipt["tus_route"],
                gain=receipt["tus_gain_nS_per_pa"],original_rebinned=rec["original_rebinned"])
    assert all(r["condition"]=="D_sham" and r["route"]=="sham" and r["gain"]==0
               for r in out["states"].values())
    assert result.delta_input!=0 and result.interaction==0 and result.delta_intrinsic==0
    return out

if __name__=="__main__" and sys.argv[1:]==["exchange"]:
    with tempfile.TemporaryDirectory() as d:
        print(json.dumps(dict(events=event_test(Path(d)),exchange=exchange(Path(d))),
                         indent=2,ensure_ascii=False,allow_nan=False))

def replay_examples():
    baseline=[]; rounding=[]
    for b in (0.,-100.,-200.,-500.):
        x=np.full(1000,b)
        x[100:120]-=20.; x[500:520]-=35.
        w=make_synthetic_waveform(x,sample_interval_ms=.1,receptor="EPSC",holding_mV=-60)
        cmd=CurrentDrive(replay_current(w,dt_ms=.1,duration_ms=100.),"Lat_E_L",0)
        r,raw=FullNetworkRunner(build_default_manifest()).run_raw("H_sham",duration_ms=100.5,current_drive=cmd)
        gid=r.waveform_drive["gid"]
        baseline.append([b,w.charge_pA_ms,r.n_spikes,r.population_spike_counts["Lat_E_L"],
                         int(sum(raw["spike_ids"]==gid)),r.waveform_drive["applied_inward_pA_ms"]])
    for amp in (100.,100.1,100.01,100.001):
        w=make_synthetic_waveform([amp]*5000,sample_interval_ms=.1,receptor="IPSC",holding_mV=0.)
        cmd=CurrentDrive(replay_current(w,dt_ms=.1,duration_ms=500.),"Lat_E_L",0)
        try:
            r=FullNetworkRunner(build_default_manifest()).run("H_sham",duration_ms=500.5,current_drive=cmd)
            rounding.append([amp,r.waveform_drive["charge_balance_residual_pA_ms"]])
        except ArithmeticError as exc:
            rounding.append([amp,str(exc)])
    return dict(baseline=baseline,rounding=rounding)

def independent_arithmetic():
    rows=[]
    for amp in (100.,100.1,100.01,100.001):
        scheduled=math.fsum([-amp]*5000)*.1
        acc=0.
        for k in range(5000):
            acc+=(-amp*.1)
        rows.append(dict(amplitude_pA=amp,scheduled_inward_pA_ms=scheduled,
                         straight_sum_pA_ms=acc,residual_pA_ms=scheduled-acc,
                         exceeds_abs_1e_9=abs(scheduled-acc)>1e-9))
    assert [r["exceeds_abs_1e_9"] for r in rows]==[False,True,True,True]
    return rows

if __name__=="__main__" and sys.argv[1:]==["prior"]:
    print(json.dumps(replay_examples(),indent=2,allow_nan=False))
if __name__=="__main__" and sys.argv[1:]==["arithmetic"]:
    print(json.dumps(independent_arithmetic(),indent=2,allow_nan=False))
