from scripts.research.build_animal_obus_psd_evidence import build_evidence


def test_animal_obus_psd_trend_is_reproducible_without_becoming_dn_evidence():
    evidence, rows = build_evidence()
    assert evidence["status"] == "animal_local_lfp_psd_trend_verified_without_raw_controls_or_dn_recording"
    assert len(rows) == 33
    assert evidence["download_audit"]["official_manifest_verified"] is True
    assert evidence["source"]["psd_only"] is True
    assert evidence["source"]["time_domain_lfp_available"] is False
    for pressure in ("2.8", "3.7", "4.1"):
        metric = evidence["pressure_summary"][pressure]["metrics"]["during_43_ratio"]
        assert metric["mean"] > 1.0
        assert metric["ratio_ci_excludes_one"] is True
    assert evidence["mechanism_decision"]["monotonic_pressure_response_demonstrated"] is False
    assert evidence["mechanism_decision"]["direct_dn_response_demonstrated"] is False
    assert evidence["mechanism_decision"]["direct_dn_optimization_allowed"] is False


def test_published_controls_are_not_misrepresented_as_downloaded_raw_controls():
    evidence, _ = build_evidence()
    controls = evidence["published_control_audit"]
    assert controls["zero_laser_control_described"] is True
    assert controls["contralateral_s1_control_described"] is True
    assert controls["zero_laser_raw_files_in_dryad_package"] is False
    assert controls["contralateral_s1_raw_files_in_dryad_package"] is False
    assert controls["somatosensory_only_matched_control"] is False
    assert evidence["source"]["animal_identity_consistent_with_paper_count"] is False
