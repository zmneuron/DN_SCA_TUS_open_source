from scripts.research.build_drg_somatosensory_mechanism_evidence import build_evidence


def test_drg_pack_resolves_the_misprinted_geo_accession():
    payload, joined, subtype_counts = build_evidence()
    gates = payload["gates"]
    correction = payload["data_availability_correction"]
    assert gates["article_declared_GSE27564_is_mismatched"] is True
    assert gates["corrected_GSE275643_verified"] is True
    assert gates["supplement_GEO_cell_identity_match"] is True
    assert correction["article_declared_accession"] == "GSE27564"
    assert correction["resolved_accession"] == "GSE275643"
    assert len(joined) == 57
    assert len(subtype_counts) == 10


def test_drg_pack_reproduces_cell_level_response_and_kinetic_counts():
    payload, _, _ = build_evidence()
    result = payload["descriptive_reproduction"]
    assert result["sequenced_cells"] == 57
    assert result["responders"] == 45
    assert result["nonresponders"] == 12
    assert result["kinetic_class_counts"] == {"T0": 12, "T1": 8, "T2": 16, "T3": 21}
    assert result["ginip_subtype_proxy"]["responders"] == 25
    assert result["ginip_subtype_proxy"]["nonresponders"] == 1


def test_drg_pack_strengthens_somatosensory_competitor_without_dn_transfer():
    payload, _, _ = build_evidence()
    gates = payload["gates"]
    assert gates["direct_peripheral_sensory_cell_response_available"] is True
    assert gates["auditory_route_required_for_in_vitro_response"] is False
    assert gates["living_peripheral_somatosensory_route_is_a_supported_competitor"] is True
    assert gates["animal_identifier_per_cell_available"] is False
    assert gates["raw_calcium_trace_per_cell_available"] is False
    assert gates["protocol_matches_transcranial_DN_candidate"] is False
    assert gates["direct_DN_subtype_response_available"] is False
    assert gates["parameter_transfer_to_DN_protocol_allowed"] is False
    assert gates["direct_DN_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False


def test_drg_pack_preserves_matrix_identifier_discrepancy():
    payload, _, _ = build_evidence()
    open_data = payload["open_data"]
    assert payload["gates"]["processed_TMM_TPM_matrices_available"] is True
    assert payload["gates"]["TMM_gene_ids_fully_represented_in_TPM"] is False
    assert open_data["TMM_gene_count"] == 26546
    assert open_data["TPM_gene_count"] == 55573
    assert open_data["TMM_only_gene_id_count"] == 16
