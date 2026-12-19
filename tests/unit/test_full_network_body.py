import pytest

from dn_sca_tus.full_network import load_body_trace, split_body_trace, summarize_body_trace


def test_body_trace_import_is_measured_interface_only(tmp_path):
    path = tmp_path / "body.csv"
    path.write_text(
        "animal_id,time_s,limb,position_cm,velocity_cm_s,contact\n"
        "A01,0.0,LF,0.0,2.0,1\n"
        "A01,0.1,LF,0.2,2.0,0\n"
        "A01,0.0,RF,0.0,1.8,1\n",
        encoding="utf-8",
    )
    trace = load_body_trace(path, evidence_label="animal")
    summary = summarize_body_trace(trace)
    assert summary["model_status"] == "measured_trace_interface_only"
    assert summary["claim_boundary"].startswith("Measured body trace")
    assert summary["limbs"]["LF"]["sample_count"] == 2
    splits = split_body_trace(trace, {"A01": "held_out"})
    assert tuple(splits) == ("held_out",)


def test_body_trace_rejects_unknown_limb(tmp_path):
    path = tmp_path / "body.csv"
    path.write_text(
        "animal_id,time_s,limb,position_cm,velocity_cm_s,contact\n"
        "A01,0.0,TAIL,0.0,2.0,1\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="invalid body trace"):
        load_body_trace(path)
