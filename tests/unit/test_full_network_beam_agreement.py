"""Frozen cross-annotation and numerical stress rules for external beam data only."""
from dataclasses import replace
from fractions import Fraction
import json

import pytest

from dn_sca_tus.full_network.beam import evaluate_beam
from dn_sca_tus.full_network.cohort import Cohort
from dn_sca_tus.full_network.file_access import handoff_bytes, stage_sources
from scripts.research import audit_network_beam as cases


def run(tmp_path, *, edit=None, labels="C"):
    table=(("K", "H_sham", ("completed:"+labels, "completed:C", "completed:C", "completed:C")),)
    def replace_frames(i, data):
        frame = data["frames"][0]
        data["frames"] = []
        if i == 0 and edit is not None:
            edit(data, frame)
    registry, opts = cases.fixture(tmp_path, table=table, front=False, edit=replace_frames)
    return evaluate_beam(registry, **opts)


def watch(time, value, foot="LH", truncate=False):
    def edit(doc, proto):
        doc["frames"] = [{**proto, "limb":foot, "time_s":time, "contact":value}]
        if value is None:
            doc["frames"][0].update(position_cm=None, velocity_cm_s=None, missing_reason="blocked")
        if truncate:
            doc["steps"][0]["off_s"] = None
    return edit


@pytest.mark.parametrize("labels,t,value,truncated",[
    ("C", 10.015001, 0, False), ("C", 10.1, 0, False), ("C", 10.194999, 0, False),
    ("C", 13.99, 0, True), ("S", 10.05, 0, False), ("M", 10., 1, False),
    ("M", 9.995, 1, False), ("M", 10.005, 1, False),
])
def test_conflict_goes_to_review_before_scoring(tmp_path, labels, t, value, truncated):
    with pytest.raises(ValueError, match=r"K-pre-1.*step 1.*frame 0"):
        run(tmp_path, labels=labels, edit=watch(t, value, truncate=truncated))


@pytest.mark.parametrize("labels,t,value,limb,n",[
    ("C", 10.015, 0, "LH", 0), ("C", 10.195, 0, "LH", 0), ("C", 10.1, 0, "RH", 0),
    ("C", 10.1, 1, "LH", 1), ("C", 10.11, None, "LH", 0), ("S", 10.11, 0, "LH", 0),
    ("S", 10.04, 1, "LH", 1), ("M", 10.005001, 1, "LH", 0), ("M", 10., 0, "LH", 1),
    ("X", 10., 1, "LH", 0),
])
def test_do_not_infer_agreement_or_mismatch_from_gaps(tmp_path, labels, t, value, limb, n):
    result = run(tmp_path, labels=labels, edit=watch(t, value, limb))
    x = result["trials"][0]
    assert x["valid_steps"] == (0 if labels == "X" else 1)
    assert x["comparable_frame_pairs"] == n
    assert result["trials"][1]["comparable_frame_pairs"] == 0
    assert not result["independent_videos_verified"]


@pytest.mark.parametrize("time",[10.01, 10.2, 14.])
def test_tied_slip_events_are_not_ordered(tmp_path, time):
    def edit(d, _):
        d["steps"][0].update(slip_times_s=[time], off_s=10.2 if time < 14 else None)
    with pytest.raises(ValueError, match="slip"):
        run(tmp_path, labels="S", edit=edit)


def test_same_foot_switch_requires_separate_times(tmp_path):
    def edit(d, _):
        d["steps"].append(cases.step(2,"M",Fraction("10.2"),"LH"))
    with pytest.raises(ValueError, match="overlapping"):
        run(tmp_path, edit=edit)


@pytest.mark.parametrize("label",["other_failure","incomplete"])
def test_truncation_must_precede_timeout(tmp_path,label):
    def edit(d, _):
        d.update(terminal=label, status_reason="censored", end_s=20., progress_cm=None)
    with pytest.raises(ValueError, match="timeout"):
        run(tmp_path,edit=edit)


@pytest.mark.parametrize("label",["completed","fall","timeout"])
def test_terminal_on_deadline(tmp_path,label):
    def edit(d, _):
        d.update(terminal=label, end_s=20., progress_cm=100 if label=="completed" else None)
    x = run(tmp_path,edit=edit)["trials"][0]
    assert x["terminal"] == label and x["crossing_s"] == (10 if label=="completed" else None)


def test_no_valid_steps_retains_empty_outcomes(tmp_path):
    table=(("K","H_sham",("completed:X","completed:","completed:C","completed:X")),)
    registry, opts=cases.fixture(tmp_path,table=table,front=False)
    result=evaluate_beam(registry,**opts)
    a=result["animals"][0]
    for r in (result["trials"][0],result["trials"][1],a["pre"]):
        assert r["valid_steps"] == 0
        assert r["affected_steps"] is None
        assert all(r.get("counts",r)[k] is None for k in ("missed_contacts","slipped_steps","slip_events"))
    assert a["pre"]["affected_bounds"] == [0.,1.]
    assert a["post"]["metrics"]["affected_fraction"] == 0.
    assert a["post"]["counts"]["slipped_steps"] == 0
    assert a["post"]["affected_bounds"] == [0.,.5]


def test_finite_speeds_do_not_overflow_median(tmp_path,monkeypatch):
    policy=replace(cases.policy(),length_cm=1e308,start_line_cm=0,finish_line_cm=1e308)
    monkeypatch.setattr(cases,"policy",lambda:policy)
    def edit(i,d):
        d.update(progress_cm=1e308,end_s=d["start_s"]+1,intervals=[],steps=[],frames=[])
    table=tuple((a,"H_sham",("completed:",)*4) for a in ("A","B","C"))
    registry, opts=cases.fixture(tmp_path,table=table,front=False,edit=edit)
    result=evaluate_beam(registry,**opts)
    json.dumps(result, allow_nan=False)
    assert result["animals"][0]["pre"]["metrics"]["median_speed_cm_s"] == 1e308
    assert result["by_condition"]["H_sham"]["metrics"]["median_speed_cm_s"]["pre"]["mean"] == 1e308


@pytest.mark.parametrize("distance,duration",[(1e308,.1),(5e-324,10.)])
def test_out_of_range_derived_speed_is_rejected(tmp_path,monkeypatch,distance,duration):
    policy=replace(cases.policy(),length_cm=distance,start_line_cm=0,finish_line_cm=distance)
    monkeypatch.setattr(cases,"policy",lambda:policy)
    def edit(i,d):
        d.update(progress_cm=distance,end_s=d["start_s"]+duration,intervals=[],steps=[],frames=[])
    registry, opts=cases.fixture(tmp_path,table=(("A","H_sham",("completed:",)*4),),front=False,edit=edit)
    with pytest.raises(ValueError,match="represent"):
        evaluate_beam(registry,**opts)


@pytest.mark.parametrize("function", [handoff_bytes,stage_sources])
def test_pending_does_not_receive_beam_file_bindings(tmp_path,function):
    registry,opts=cases.fixture(tmp_path,table=cases.TABLE[:1])
    group=Cohort(registry.cohort.animals,"pending")
    pending=group.register([replace(s,evidence_label="pending",preparation="behavior") for s in registry.samples])
    args=(pending,) if function is handoff_bytes else (pending,None)
    with pytest.raises(ValueError):
        function(*args,beam_files=opts["files"])
