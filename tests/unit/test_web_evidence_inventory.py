from scripts.research.search_dn_tus_evidence_web import CURATED_RECORDS, apply_manual_audit, classify, deduplicate


def test_direct_dn_controlled_metadata_is_highest_candidate_tier():
    result = classify(
        {
            "title": "Dentate nucleus focused ultrasound electrophysiology",
            "description": "Neural recording with auditory masking and sham control",
        }
    )
    assert result["evidence_tier"] == "tier_a_candidate_direct_dn_controlled"


def test_metadata_candidate_is_not_formal_direct_dn_evidence():
    result = apply_manual_audit({"doi": "10.0000/unverified"})
    assert result["audit_status"] == "metadata_screen_only"
    assert result["formal_dn_direct_use_allowed"] is False


def test_verified_dcn_dataset_remains_non_ultrasound_prior():
    result = apply_manual_audit({"doi": "https://doi.org/10.5281/zenodo.4976718"})
    assert result["usable_evidence_tier"] == "tier_d_non_ultrasound_dn_prior"
    assert result["formal_dn_direct_use_allowed"] is False


def test_known_false_positive_is_rejected():
    result = apply_manual_audit({"doi": "10.5281/zenodo.45472"})
    assert result["audit_status"] == "rejected_metadata_false_positive"
    assert result["usable_evidence_tier"] == "rejected"


def test_lcn_auditory_preprint_is_aggregate_not_direct_dn():
    result = apply_manual_audit({"doi": "10.21203/rs.3.rs-8129088/v1"})
    assert result["usable_evidence_tier"] == "tier_b_lcn_network_disambiguation_aggregate"
    assert result["formal_dn_direct_use_allowed"] is False


def test_cerebellar_cortex_cellular_study_is_upstream_not_dn():
    result = apply_manual_audit({"doi": "10.1016/j.brs.2023.05.012"})
    assert result["usable_evidence_tier"] == "tier_b_cerebellar_upstream_cellular_aggregate"
    assert result["formal_dn_direct_use_allowed"] is False


def test_curated_acoustic_and_disease_records_remain_nonformal():
    records = deduplicate(list(CURATED_RECORDS))
    by_doi = {str(row.get("doi", "")).lower(): row for row in records}
    assert by_doi["10.34133/adi.0122"]["usable_evidence_tier"] == "tier_b_rat_skull_acoustic_aggregate"
    assert by_doi["10.7554/elife.91483"]["usable_evidence_tier"] == "tier_b_cn_disease_source_data"
    assert by_doi["10.34133/adi.0122"]["formal_dn_direct_use_allowed"] is False
    assert by_doi["10.7554/elife.91483"]["formal_dn_direct_use_allowed"] is False
