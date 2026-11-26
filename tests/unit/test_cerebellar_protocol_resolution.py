from scripts.research.audit_cerebellar_protocol_resolution import build_audit


def test_cerebellar_protocol_resolution_rejects_unlinked_parameter_transfer():
    payload = build_audit()
    gates = payload["gates"]
    assert gates["version_history_hash_resolved"] is True
    assert gates["version_2_additions_identified"] is True
    assert gates["candidate_system_publication_found"] is True
    assert gates["explicit_dataset_publication_link_verified"] is False
    assert gates["candidate_publication_parameter_transfer_allowed"] is False
    assert gates["animal_species_and_group_mapping_resolved"] is False
    assert gates["formal_cerebellar_local_dose_resolved"] is False
    assert gates["direct_DN_optimization_allowed"] is False
    assert payload["dataset_versions"]["version_2_added_files"] == [
        "20s _ USAE _ amplitude _ temperature _ time series of bovine heart tissue.xlsx",
        "day 0(Ok).xlsx",
    ]
