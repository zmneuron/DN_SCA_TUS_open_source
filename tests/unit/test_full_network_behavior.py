"""Synthetic beam event fixtures. Never infer movement from a neural spike count."""
import pytest
from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest, summarize_behavior


def e(label,t,**kw):
    return dict(event=label,time_s=t,**kw)


def test_empty_is_not_a_measured_zero_trial():
    m=summarize_behavior([])
    assert m.incomplete and m.valid_steps==0 and m.beam_time_s is None
    assert m.falls is m.slips is m.drags is m.pauses is m.refused is None
    assert not m.observed and not m.generated


def test_clock_offset_is_not_traversal_time():
    for t in (0,10,40):
        trial=summarize_behavior([e("start",t),e("complete",t+4)])
        assert trial.beam_time_s==4.
        assert trial.speed_cm_s is None
        assert not trial.incomplete


@pytest.mark.parametrize("events",[
    [e("refused",1),e("complete",6)],[e("fall",2),e("step",3)],
    [e("start",10),e("complete",1)],[e("start",1),e("complete",1)],
    [e("start",0),e("complete",4),e("fall",5)],[e("start",0),e("failure",3),e("complete",5)],
    [e("start",0,animal_id="A"),e("complete",1,animal_id="B")],
    [e("start",0),e("complete",1,speed_cm_s=-1)],[e("complete",2)],
    [e("step",0,limb="LF"),e("slip",1,limb="RH"),e("incomplete",2)],
    [e("start",True),e("complete",4)],[e("unknown",1)],[e("slip",2)],
])
def test_ambiguous_legacy_annotations_not_reported(events):
    with pytest.raises(ValueError):
        summarize_behavior(events)


def test_independent_annotations_cannot_create_a_generated_trajectory():
    runner=FullNetworkRunner(build_default_manifest())
    with pytest.raises(ValueError):
        runner.run("D_sham",duration_ms=20.,behavior_events=[e("start",10.),e("complete",14.)])
    record=runner.run("D_sham",duration_ms=20.)
    assert record.behavior["incomplete"] and record.behavior["valid_steps"]==0
    assert record.behavior["terminal"]=="not_collected" and not record.behavior["generated"]
    assert not record.motor_output["body_connected"]


@pytest.mark.parametrize("bad", [[], {}, True, 3, None])
def test_bad_event_type_rejected(bad):
    with pytest.raises(ValueError):
        summarize_behavior([e(bad,0)])
