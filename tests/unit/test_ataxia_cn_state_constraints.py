from scripts.research.build_ataxia_cn_state_constraints import build_constraints


def test_ataxia_constraints_use_animals_for_inference():
    payload = build_constraints()
    counts = payload["figure1"]["group_counts"]
    assert counts["Ataxia"] == {"cells": 24, "animals": 5}
    assert counts["Control"] == {"cells": 33, "animals": 9}
    assert payload["figure1"]["ataxia_vs_control_animal_level"]["CV2"]["ataxia_animal_count"] == 5


def test_sca1_constraint_is_descriptive_without_mouse_ids():
    payload = build_constraints()
    sca1 = payload["figure2_sca1"]
    assert sca1["animal_level_inference_allowed"] is False
    assert sca1["sca1_isi_25_median"] > sca1["control_isi_25_median"]
    assert any("Treat all SCA models" in item for item in payload["forbidden_uses"])


def test_rate_only_sca_claim_is_rejected():
    payload = build_constraints()
    assert "firing-rate elevation alone" in payload["figure1"]["ataxia_signature"]["interpretation"]
    assert any("average DN firing rate" in item for item in payload["allowed_uses"])
