"""Adversarial checks of the opt-in synthetic arithmetic control only."""
from dataclasses import replace
import json
from pathlib import Path
import os

import pytest

from dn_sca_tus.full_network import conditional as c, scalar_control as sc
from dn_sca_tus.full_network.cohort import _encode, unblind_holdout
from scripts.research.audit_network_conditional import fixture


def setup(tmp_path, edit=None):
    r, opts, shared, files, _, outcomes = fixture(tmp_path, edit=edit)
    files = {k:v for k,v in files.items() if k.endswith("-4")}
    spec = dict(measurement_policy=opts["measurement_policy"], channel=opts["channels"][-1],
                seed=opts["seed"], outcome_files=opts["outcome_files"], feature_files=files)
    return r, opts, shared, spec, outcomes


def ready(tmp_path, edit=None):
    r, _, shared, spec, outcomes = setup(tmp_path, edit)
    plan = c.freeze_scalar_control(r, **shared, **spec)
    return r, shared, dict(**shared,plan_sha256=plan), spec["feature_files"], outcomes


def watch(monkeypatch, paths):
    blocked = {Path(p).resolve() for p in paths}
    def trace(fn):
        def inner(path, *args, **kw):
            if not isinstance(path,int) and Path(path).resolve() in blocked:
                raise AssertionError(f"opened a protected source {path}")
            return fn(path,*args,**kw)
        return inner
    monkeypatch.setattr(os,"open",trace(os.open))
    monkeypatch.setattr(Path,"open",trace(Path.open))


def test_scalar_only_and_no_outcomes_before_joint_freeze(tmp_path, monkeypatch):
    r, _, shared, spec, outcomes = setup(tmp_path)
    calls = []
    original = sc.predict
    def spy(x):
        assert type(x) is float
        calls.append(x)
        return original(x)
    def never(*a, **k):
        pytest.fail("external packet or caller-supplied prediction used")
    with monkeypatch.context() as m:
        watch(m,spec["outcome_files"].values())
        m.setattr(sc,"predict",spy)
        m.setattr(c,"_anonymous_packet",never)
        m.setattr(c,"prediction_response",never)
        plan = c.freeze_scalar_control(r, **shared, **spec)
        keys = c.run_scalar_control(r, **shared, plan_sha256=plan, files=spec["feature_files"])
        assert sorted(calls) == [40.,41.,42.,43.]
        assert set(keys) == set(outcomes) and all(len(v)==64 for v in keys.values())
        assert not (shared["ledger"]/sc.AUDIT).exists()
        assert (shared["custody"].location/sc.AUDIT).exists()
        with pytest.raises(ValueError):
            unblind_holdout(r,**shared,split="final_confirmatory",freeze_sha256=keys["final_confirmatory"],
                            outcomes=outcomes["final_confirmatory"])
    for split, group in outcomes.items():
        report = unblind_holdout(r,**shared,split=split,freeze_sha256=keys[split],outcomes=group)
        assert report["prediction_type"] == "synthetic_arithmetic_control"
        assert report["scalar_control"]["scalar_relation_recomputed"]
        assert not report["scalar_control"]["external_packet_released"]
        assert not any(report[k] for k in ("animal_confirmatory","algorithm_execution_verified",
                "derived_input_lineage_verified","row_independence_verified","biological_validation"))
        for animal in report["endpoints"]["firing_rate_hz"]["animals"]:
            assert animal["prediction"] == (40+int(animal["animal_id"][-1]))/20
    with pytest.raises(ValueError):
        c.run_scalar_control(r, **shared, plan_sha256=plan, files=spec["feature_files"])


@pytest.mark.parametrize("evidence", ["animal", "public-neighbor", "pending"])
def test_real_and_external_labels_cannot_be_enabled(tmp_path, evidence):
    reg, _, shared, spec, _ = setup(tmp_path)
    cohort = replace(reg.cohort,evidence_label=evidence)
    r = cohort.register(replace(s,evidence_label=evidence,preparation="terminal_slice") for s in reg.samples)
    with pytest.raises(ValueError, match="synthetic"):
        c.freeze_scalar_control(r,**shared,**spec)
    assert not (shared["custody"].location/c.PLAN).exists()


@pytest.mark.parametrize("field", ["channel", "feature", "preparation", "target", "extra", "execution", *c.ALGORITHMS])
def test_fixed_policy_and_artifacts(tmp_path, field):
    r, opts, shared, spec, _ = setup(tmp_path)
    if field == "channel":
        spec["channel"] = opts["channels"][0]
    if field == "feature":
        spec["channel"] = replace(spec["channel"],features=("capacitance",))
    if field == "preparation":
        spec["measurement_policy"] = replace(spec["measurement_policy"],preparation="in_vivo")
    with pytest.raises(ValueError):
        if field in ("preparation","channel","feature"):
            c.freeze_scalar_control(r, **shared, **spec)
        else:
            opts.update(sc.pins(), execution=sc.NAME)
            if field != "extra":
                opts.update(channels=(spec["channel"],),feature_files=spec["feature_files"])
            if field in c.ALGORITHMS:
                opts[field] = "e"*64
            if field == "execution":
                opts["execution"] = "arbitrary"
            if field == "target":
                opts["endpoint_names"] = ("cv2",)
            c.freeze_inputs(r, **shared, **opts)
    assert not (shared["custody"].location/c.PLAN).exists()


def test_preflight_upgrade_and_mix_do_not_use_authorization(tmp_path,monkeypatch):
    r,shared,kw,files,outcomes = ready(tmp_path)
    root = shared["custody"].location
    with monkeypatch.context() as m:
        watch(m, list(files.values())+[p for h in outcomes.values() for p in h.files.values()])
        with pytest.raises(ValueError,match="execution"):
            c.issue_inputs(r,**kw,files=files)
        with pytest.raises(ValueError,match="execution"):
            c.seal_predictions(r,**kw,response={})
        pins = sc.pins()
        m.setattr(sc,"pins",lambda:{**pins, "code_sha256":"0"*64})
        with pytest.raises(ValueError,match="parameters changed"):
            c.run_scalar_control(r, **kw, files=files)
        assert not (root/c.ACCESS).exists()
    assert c.run_scalar_control(r, **kw, files=files).keys() == outcomes.keys()


def test_external_plan_cannot_gain_control_status(tmp_path):
    r,opts,shared,_,_ = setup(tmp_path)
    pid=c.freeze_inputs(r,**shared,**opts)
    with pytest.raises(ValueError, match="execution"):
        c.run_scalar_control(r,**shared,plan_sha256=pid,files=opts["feature_files"])
    assert not (shared["custody"].location/c.ACCESS).exists()
    packet=c.issue_inputs(r,**shared,plan_sha256=pid,files=opts["feature_files"])
    assert packet["schema"]=="anonymous-conditional-inputs/3" and len(packet["rows"])==4


@pytest.mark.parametrize("value", [2.075, 0., float("nan"), 2, True, None])
def test_wrong_result_consumes_feature_access(tmp_path,monkeypatch,value):
    r,shared,kw,files,_ = ready(tmp_path)
    root=shared["custody"].location
    monkeypatch.setattr(sc,"predict",lambda x:value)
    with pytest.raises(ValueError,match="arithmetic mismatch"):
        c.run_scalar_control(r,**kw,files=files)
    assert (root/c.ACCESS).exists() and (root/"inputs.failed.json").exists()
    assert not (root/c.ISSUED).exists() and not (root/c.BOUND).exists()
    with pytest.raises(ValueError,match="already attempted"):
        c.run_scalar_control(r,**kw,files=files)


def test_substitution_of_both_operands_preserves_ratio_but_is_rejected(tmp_path,monkeypatch):
    r,shared,kw,files,_=ready(tmp_path)
    root=shared["custody"].location
    monkeypatch.setattr(sc,"record",lambda x:{"x":x+20.,"y":(x+20.)/20.})
    with pytest.raises(ValueError,match="medians"):
        c.run_scalar_control(r,**kw,files=files)
    assert (root/"inputs.prediction_failed.json").exists()
    assert not (root/c.BOUND).exists() and not (shared["ledger"]/"joint.json").exists()


@pytest.mark.parametrize("side", ["x","y","swap","extra","plan","format","delete"])
def test_any_trace_change_before_disclosure_stays_closed(tmp_path,monkeypatch,side):
    r,shared,kw,files,outcomes = ready(tmp_path)
    keys = c.run_scalar_control(r,**kw,files=files)
    root = shared["custody"].location
    path = root/sc.AUDIT
    data = json.loads(path.read_bytes())
    rows = data["rows"]
    a,b = list(rows)[:2]
    if side == "swap":
        rows[a],rows[b] = rows[b],rows[a]
    elif side in ("x","y"):
        rows[a][side] += 1.
    elif side=="extra":
        rows[a]["split"] = "held_out"
    elif side=="plan":
        data["plan_sha256"] = "a"*64
    if side=="delete":
        path.unlink()
    else:
        path.write_bytes(_encode(data)+(b" " if side=="format" else b""))
    watch(monkeypatch,[p for group in outcomes.values() for p in group.files.values()])
    with pytest.raises(ValueError):
        unblind_holdout(r,**shared,split="held_out",freeze_sha256=keys["held_out"],outcomes=outcomes["held_out"])
    assert not (root/"held_out.opened.json").exists()


def test_same_number_with_wrong_unit_fails_closed(tmp_path):
    def edit(i, j, rows):
        if (i,j)==(1,4):
            rows[0]["unit"]="Ohm"
    r,shared,kw,files,_ = ready(tmp_path,edit)
    with pytest.raises(ValueError,match="scaled"):
        c.run_scalar_control(r,**kw,files=files)
    assert (shared["custody"].location/"inputs.failed.json").exists()
