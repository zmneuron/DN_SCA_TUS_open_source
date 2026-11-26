from scripts.research.build_cerebellar_cortex_direct_pack import build_pack


def test_cerebellar_cortex_cellular_evidence_is_not_dn_evidence():
    payload = build_pack()
    boundary = payload["dn_transfer_boundary"]
    assert boundary["direct_dn_recording"] is False
    assert boundary["absolute_dn_parameter_fit_allowed"] is False
    assert all(boundary[key] is False for key in ("DN_E_identity", "DN_I_local_identity", "DN_I_NO_identity"))


def test_cerebellar_cortex_pack_preserves_pc_competing_route():
    payload = build_pack()
    assert "Purkinje cells" in payload["experimental_evidence"]["cell_types"]
    assert payload["experimental_evidence"]["dose_dependence_reported"] is True
    assert payload["public_data_search"]["matching_dataset_count"] == 0
    assert any("PC-mediated" in item for item in payload["mechanism_constraints"])
