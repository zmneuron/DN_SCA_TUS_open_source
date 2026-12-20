import pytest

from dn_sca_tus.full_network import load_body_trace, split_body_trace, summarize_body_trace
from dn_sca_tus.full_network.cohort import Animal, Cohort


def test_body_trace_import_is_diagnostic_only(tmp_path):
    path = tmp_path / "body.csv"
    path.write_text(
        "animal_id,time_s,limb,position_cm,velocity_cm_s,contact\n"
        "A01,0.0,LF,0.0,2.0,1\n"
        "A01,0.1,LF,0.2,2.0,0\n"
        "A01,0.0,RF,0.0,1.8,1\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_body_trace(path, evidence_label="animal")
    trace = load_body_trace(path, evidence_label="synthetic")
    summary = summarize_body_trace(trace)
    assert summary["model_status"] == "unregistered_trace_diagnostic"
    assert summary["claim_boundary"].startswith("Unregistered diagnostic")
    assert summary["limbs"]["LF"]["sample_count"] == 2
    assert summary["limbs"]["RF"]["contact_fraction"] is None
    with pytest.raises(ValueError):
        split_body_trace(trace, {"A01":"held_out"})
    splits = split_body_trace(trace,Cohort((Animal("A01","L","train","D_sham","b"),)))
    assert tuple(splits) == ("train",)


def test_body_trace_rejects_unknown_limb(tmp_path):
    path = tmp_path / "body.csv"
    path.write_text(
        "animal_id,time_s,limb,position_cm,velocity_cm_s,contact\n"
        "A01,0.0,TAIL,0.0,2.0,1\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="invalid body trace"):
        load_body_trace(path)
