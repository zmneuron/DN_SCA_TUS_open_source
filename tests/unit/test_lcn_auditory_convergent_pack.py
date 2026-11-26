from scripts.research.build_lcn_auditory_convergent_pack import build_pack


def test_lcn_auditory_pack_is_aggregate_and_fail_closed():
    payload = build_pack()
    assert payload["data_availability"]["public_raw_eeg"] is False
    assert payload["experimental_design"]["direct_dn_recording"] is False
    assert payload["experimental_design"]["dn_subtype_identity"] is False
    assert payload["sonication"]["carrier_frequency_hz"] == 350000.0
    assert payload["sonication"]["duty_cycle_fraction"] == 0.5
    assert any("Fit DN_E" in item for item in payload["forbidden_uses"])
    assert payload["data_availability"]["europe_pmc_has_data"] == "N"
    assert payload["data_availability"]["europe_pmc_has_supplement"] == "N"


def test_lcn_auditory_pack_preserves_convergent_interpretation():
    payload = build_pack()
    constraints = " ".join(payload["mechanism_constraints"])
    assert "Pure auditory-only" in constraints
    assert "Pure direct-target-only" in constraints
    assert payload["aggregate_observations"]["AUD_motor_lateralization_detected"] is False
