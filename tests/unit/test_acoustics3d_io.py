from __future__ import annotations

import h5py

from dn_sca_tus.acoustics3d import audit_field, generate_deterministic_fixture, summarize_hdf5, write_research_field_hdf5

from test_acoustics3d_schema import make_anatomy


def test_hdf5_contains_masks_provenance_and_formal_block(tmp_path) -> None:
    field = generate_deterministic_fixture(make_anatomy(), 1e6, 350.0, 0.05)
    audit = audit_field(field, temperature_rise_c=0.2)
    path = write_research_field_hdf5(field, audit, tmp_path / "field.h5")
    summary = summarize_hdf5(path)
    assert summary["evidence_level"] == "hypothesis_only"
    assert summary["formal_use_allowed"] is False
    assert len(summary["sha256"]) == 64
    with h5py.File(path, "r") as handle:
        assert set(handle["masks"]) == {"air", "brain", "dn_proxy", "pc_proxy", "skull", "soft_tissue"}
        assert not bool(handle.attrs["formal_use_allowed"])

