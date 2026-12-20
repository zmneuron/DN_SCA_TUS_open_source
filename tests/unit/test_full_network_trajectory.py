"""Check conservation of valid observation time on a variable-rate camera stream."""
import pytest

from dn_sca_tus.full_network import body
from dn_sca_tus.full_network.cohort import Animal, Cohort


KEY=dict(animal_id="A",sample_id="sample",phase="pre",ordinal=1,unit_id="run-one")


def frame(n,t,contact,**extra):
    row=dict(**KEY,frame=n,time_s=t,limb="LH",contact=contact,position_cm=t,
             velocity_cm_s=(2.,-2.,7.)[min(2,n)],missing_reason=None)
    if contact is None:
        row.update(missing_reason="occlusion",position_cm=None,velocity_cm_s=None)
    row.update(extra)
    return row


def report(rows, **kwargs):
    return body.frame_summary(rows,**{"identity":KEY,"begin_s":0.,"stop_s":.4,"max_gap_s":.3,**kwargs})


def write(tmp_path, data):
    path=tmp_path/"unregistered.csv"
    path.write_text("animal_id,time_s,limb,position_cm,velocity_cm_s,contact\n"+data)
    return path


def test_contact_is_a_duration_ratio():
    rows=[frame(0,0.,1),frame(1,.1,0),frame(2,.4,1)]
    values=report(rows)
    row=values["LH"]
    assert row["sample_count"]==3 and row["valid_intervals"]==2
    assert row["covered_s"]==.4 and row["uncovered_s"]==0.
    assert row["contact_fraction"]==.25 and row["mean_velocity_cm_s"]==-1.
    assert values["RH"]["contact_fraction"] is None and values["RH"]["uncovered_s"]==.4


@pytest.mark.parametrize("rows",[
    [],[frame(0,.2,0)], [frame(1,.05,1),frame(3,.1,0)],
    [frame(0,0.,1),frame(1,.1,None),frame(2,.2,0)],
    [frame(0,0.,1),frame(1,.300001,0)]])
def test_visibility_gaps_do_not_manufacture_stance_time(rows):
    row=report(rows)["LH"]
    assert row["covered_s"]==0. and row["uncovered_s"]==.4
    assert row["mean_velocity_cm_s"] is row["contact_fraction"] is None


@pytest.mark.parametrize("bad",[
    dict(animal_id="B"),dict(unit_id="two"),dict(sample_id="other"),dict(phase="post"),
    dict(ordinal=2),dict(ordinal=True),dict(frame=0),dict(time_s=0),dict(time_s=.5),
    dict(frame=True),dict(frame=-1),dict(position_cm=True),dict(velocity_cm_s=float("inf")),
    dict(unknown=1),dict(contact=False),dict(contact=2),dict(contact=None),
    dict(missing_reason="unexplained"),dict(limb="hind")])
def test_frame_conflicts_are_not_ignored(bad):
    second={**frame(1,.1,1),**bad}
    with pytest.raises(ValueError):
        report([frame(0,0.,1),second])


def test_valid_frames_across_limbs_share_one_clock():
    a=frame(0,.1,0)
    with pytest.raises(ValueError):
        report([a,frame(0,.2,1,limb="RH")])
    with pytest.raises(ValueError):
        report([a,frame(1,.05,1,limb="RH")])
    results=report([a,frame(1,.2,1),frame(0,.1,1,limb="RH"),frame(1,.2,0,limb="RH")])
    assert results["RH"]["contact_fraction"]==1.
    assert results["LH"]["contact_fraction"]==0.


@pytest.mark.parametrize("label",["animal","animal-confirmatory","public-neighbor","measured","unverified"])
def test_legacy_reader_cannot_upgrade_itself(tmp_path,label):
    path=write(tmp_path,"A,0,LH,0,2,1\n")
    with pytest.raises(ValueError):
        body.load_body_trace(path,evidence_label=label)


@pytest.mark.parametrize("data",[
    "A,0,LH,0,2,1\nB,1,LH,0,2,0\n","A,0,LH,0,2,1\nA,0,LH,0,2,0\n",
    "A,1,LH,0,2,1\nA,0,LH,0,2,0\n","A,0,LH,0,2,1,additional\n"])
def test_legacy_reader_rejects_mixed_or_ambiguous_rows(tmp_path,data):
    with pytest.raises(ValueError):
        body.load_body_trace(write(tmp_path,data),evidence_label="synthetic")


def test_legacy_splits_cannot_override_the_cohort(tmp_path):
    trace=body.load_body_trace(write(tmp_path,"A,0,LH,0,2,1\n"),evidence_label="synthetic")
    with pytest.raises(ValueError):
        body.split_body_trace(trace,{"A":"train","a":"held_out"})
    cohort=Cohort((Animal("A","L","pilot","D_sham","b"),))
    assert list(body.split_body_trace(trace,cohort))==["pilot"]
    with pytest.raises(ValueError):
        body.split_body_trace(trace,Cohort((Animal("A","L","held_out","D_sham","b"),)))
