"""Synthetic raw-to-summary custody. No measured animal recordings."""
from dataclasses import replace
from hashlib import sha256
import json
import math

import pytest

from dn_sca_tus.full_network.clamp import detect, preprocessing_bytes
from dn_sca_tus.full_network.conditional import (
    Channel, freeze_inputs, issue_inputs, prediction_response, seal_predictions,
)
from dn_sca_tus.full_network.cohort import unblind_holdout
from scripts.research.audit_network_clamp import fixture, make_rule


def release(f, *, pin=None):
    reg,opts,shared,*_=f
    key=freeze_inputs(reg,**opts,**shared) if pin is None else pin
    packet=issue_inputs(reg,**shared,plan_sha256=key,files=opts["feature_files"],clamp_files=opts["clamp_files"])
    return key,packet


def response(f,packet):
    return prediction_response(packet,{k:{"firing_rate_hz":2.} for k in packet["rows"]},artifacts=f[3])


def test_rectangles_are_recomputed_and_no_raw_information_leaves_custody(tmp_path):
    f=fixture(tmp_path,duration_ms=1000.)
    _,packet=release(f)
    assert packet["verified_origin"] is None and not packet["algorithm_execution_verified"]
    assert len(packet["rows"])==4 and "CLAMP-MOUSE" not in json.dumps(packet)
    for row in packet["rows"].values():
        for kind in ("EPSC","IPSC"):
            assert row[kind+".event_rate"]==2.
            assert row[kind+".mean_abs_charge"]==pytest.approx(.0275)
            assert row[kind+".mean_abs_peak"]==27.5
    root=f[2]["custody"].location
    audit=json.loads((root/"inputs.clamp.json").read_text())
    assert len(audit["recordings"])==8 and not audit["verified_acquisition"]
    for report in audit["recordings"].values():
        assert [e["start_index"] for e in report["events"]]==[100,500]
        assert [e["stop_index"] for e in report["events"]]==[110,510]
        assert [e["absolute_pC"] for e in report["events"]]==pytest.approx([.02,.035])
        assert report["event_count"]==2 and report["features"]["iei_cv"] is None
        assert report["source_sha256"] not in json.dumps(packet)
    assert not (f[2]["ledger"]/"inputs.clamp.json").exists()


def test_rate_and_charge_cannot_export_decimal_tail(tmp_path):
    def edit(i,j,raw,rows):
        if i%2:
            rows[0]["value"]+=5e-9
            rows[1]["value"]-=1e-11
            rows[2]["value"]+=1e-11
    _,packet=release(fixture(tmp_path,edit=edit))
    assert len({json.dumps(x,sort_keys=True) for x in packet["rows"].values()})==1


def test_zero_release_has_positive_zero_and_undefined_shape(tmp_path):
    f=fixture(tmp_path,features=("event_rate",),events=False)
    _,packet=release(f)
    assert all(v==0 and math.copysign(1.,v)==1 for row in packet["rows"].values() for v in row.values())
    audit=json.loads((f[2]["custody"].location/"inputs.clamp.json").read_text())
    for report in audit["recordings"].values():
        assert report["events"]==[] and report["features"]["mean_abs_charge"] is None


def test_zero_event_cannot_supply_mean_or_interval(tmp_path):
    with pytest.raises(ValueError):
        release(fixture(tmp_path,events=False))


@pytest.mark.parametrize("fault",["threshold","charge_1000","sample","unit","series","delta","filter",
        "voltage","junction","reversal","polarity","access","cell","temperature","unknown","bool","nan",
        "missing","blank","clipped","space","compensated","kinetics","count_no_rate","changed_raw"])
def test_original_or_recomputed_feature_conflict_is_terminal(tmp_path,fault):
    def edit(i,j,r,rows):
        if (i,j)!=(1,0):
            return
        if fault=="threshold":
            for row in rows:
                row["event_count"]=1
                row["value"]={"event_rate":10.,"mean_abs_peak":35.,"mean_abs_charge":.035}[row["feature"]]
        if fault=="charge_1000": rows[2]["value"]=27.5
        if fault=="sample": r["sample_index"][0]+=1
        if fault=="unit": r["current_unit"]="nA"
        if fault=="series": r["series_before_MOhm"]=20.
        if fault=="delta": r["series_after_MOhm"]=13.
        if fault=="filter": r["acquisition_filter_sha256"]="e"*64
        if fault=="voltage": r["command_mV"]+=5.
        if fault=="junction": r["junction_mV"]+=5.
        if fault=="reversal": r["reversal_mV"]=-75.
        if fault=="polarity": r["current_pA"]=[-x for x in r["current_pA"]]
        if fault=="access": r["current_pA"][123]=-200.
        if fault=="cell": r["unit_id"]="other"
        if fault=="temperature": r["temperature_C"]=34.5
        if fault=="unknown": r["outcome"]="revealed"
        if fault=="bool": r["current_pA"][2]=True
        if fault=="nan": r["current_pA"][3]="NaN"
        if fault=="missing": r["current_pA"].pop()
        if fault=="blank": r["current_pA"][2]+=10.
        if fault=="clipped": r["current_pA"][-1]=-35.
        if fault=="space": r["space_clamp_review"]="unchecked"
        if fault=="compensated": r["compensated"]=1
        if fault=="kinetics": r["offline_filter"]="smoothed"
        if fault=="count_no_rate":
            for row in rows: row["event_count"]=3
    f=fixture(tmp_path,edit=edit,features=("mean_abs_peak",) if fault=="count_no_rate" else
              ("event_rate","mean_abs_peak","mean_abs_charge"))
    reg,opts,shared,*_=f
    pin=freeze_inputs(reg,**opts,**shared)
    if fault=="changed_raw":
        p=next(iter(opts["clamp_files"].values()))
        p.write_text(p.read_text()+" ")
    with pytest.raises(ValueError):
        release(f,pin=pin)
    root=shared["custody"].location
    assert (root/"inputs.failed.json").exists() and not (root/"inputs.issued.json").exists()
    with pytest.raises(ValueError):
        release(f,pin=pin)


@pytest.mark.parametrize("fault",["missing","shared","outcome","different_rule","changed_hash","legacy","wrong_polarity"])
def test_contract_before_sample_open(tmp_path,fault):
    reg,opts,shared,*_=fixture(tmp_path)
    raws=opts["clamp_files"]
    keys=list(raws)
    if fault=="missing": raws.pop(keys[0])
    if fault=="shared": raws[keys[0]]=raws[keys[1]]
    if fault=="outcome": raws[keys[0]]=next(iter(opts["outcome_files"].values()))
    if fault=="different_rule": opts["clamp_rules"]=tuple(replace(r,threshold_pA=30.) for r in opts["clamp_rules"])
    if fault=="changed_hash": opts["preprocessing_sha256"]="f"*64
    if fault=="legacy": opts.pop("clamp_files")
    with pytest.raises(ValueError):
        if fault=="wrong_polarity":
            opts["clamp_rules"]=tuple(replace(r,polarity=-r.polarity) for r in opts["clamp_rules"])
            opts["preprocessing_sha256"]=sha256(preprocessing_bytes(opts["channels"],opts["clamp_rules"])).hexdigest()
        freeze_inputs(reg,**opts,**shared)
    assert not (shared["custody"].location/"inputs.opened.json").exists()


@pytest.mark.parametrize("phase",["seal","disclosure"])
def test_private_clamp_audit_is_bound_through_unblinding(tmp_path,phase):
    f=fixture(tmp_path)
    reg,opts,shared,_,outcomes=f
    pin,packet=release(f)
    if phase=="disclosure":
        keys=seal_predictions(reg,**shared,plan_sha256=pin,response=response(f,packet))
    audit=shared["custody"].location/"inputs.clamp.json"
    audit.write_text("{}")
    with pytest.raises(ValueError):
        if phase=="seal":
            seal_predictions(reg,**shared,plan_sha256=pin,response=response(f,packet))
        else:
            unblind_holdout(reg,**shared,split="held_out",freeze_sha256=keys["held_out"],
                            outcomes=outcomes["held_out"])


def test_detect_exact_edges_narrow_and_resolvable_iei():
    r=make_rule("IPSC")
    result=detect([0.]*20+[10.,10.,0.,0.,10.,10.,0.,0.,0.,11.,11.,0.,10.,0.],r,10000.)
    assert len(result["discarded_short"])==1
    assert result["features"]["iei_cv"]==pytest.approx(math.sqrt(.5)/4.5)
    assert result["events"][0]["first_peak_index"]==0
    assert result["events"][0]["absolute_pC"]==pytest.approx(.002)
    with pytest.raises(ValueError):
        detect([0.]*20+[15.,20.,0.,30.,10.,0.],r,10000.)


@pytest.mark.parametrize("key,value",[("min_gap_samples",True),("min_width_samples",0),
        ("baseline_samples",0),("threshold_pA",0.),("polarity",True),("max_series_MOhm",-1.),
        ("max_series_change_fraction",float("nan")),("max_uncompensated_error_mV",0.)])
def test_invalid_detector_declarations(key,value):
    with pytest.raises(ValueError):
        replace(make_rule("IPSC"),**{key:value})


def test_unverified_kinetics_refused():
    with pytest.raises(ValueError):
        preprocessing_bytes([Channel("IPSC",("decay",),100.,0.,sampling_rate_hz=10000.)],[make_rule("IPSC")])
