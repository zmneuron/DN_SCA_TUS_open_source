from pathlib import Path

import h5py
import numpy as np

from dn_sca_tus.acoustics import load_acoustic_field
from dn_sca_tus.acoustics3d import export_research_field_for_runtime


def test_export_research_field_for_runtime(tmp_path: Path):
    source = tmp_path / "research.h5"
    scaffold = tmp_path / "scaffold.h5"
    output = tmp_path / "runtime.h5"
    with h5py.File(source, "w") as handle:
        handle.create_dataset("pressure_peak_kpa", data=np.full((4, 4, 4), 200.0))
        handle.create_dataset("phase_rad", data=np.zeros((4, 4, 4)))
        handle.attrs["affine_mm_json"] = "[[1,0,0,-2],[0,1,0,-2],[0,0,1,-2],[0,0,0,1]]"
        handle.attrs["spacing_mm_json"] = "[1,1,1]"
        handle.attrs["anatomy_metadata_json"] = (
            '{"dn_proxy_center_mm":[0,0,0],"dn_proxy_radii_mm":[1,1,1]}'
        )
        handle.attrs["simulation_metadata_json"] = "{}"
        handle.attrs["audit_json"] = (
            '{"metrics":{"temperature_rise_c_screening":0.2,'
            '"mechanical_index_screening":0.3,"isppa_w_cm2_screening":1.0,'
            '"ispta_w_cm2_screening":0.1}}'
        )
        handle.attrs["evidence_level"] = "hypothesis_only"
        handle.attrs["carrier_freq_hz"] = 500000.0
        handle.attrs["source_pressure_kpa"] = 300.0
        handle.attrs["simulation_kind"] = "deterministic_fixture"
    with h5py.File(scaffold, "w") as handle:
        placement = handle.create_group("placement")
        for offset, cell_type in enumerate(
            (
                "dn_excitatory_glutamatergic",
                "dn_inhibitory_local",
                "dn_inhibitory_nucleo_olivary",
            )
        ):
            chunk = placement.create_group(cell_type).create_group("0")
            chunk.create_dataset(
                "position",
                data=np.asarray([[offset, offset, offset], [100 + offset, 100 + offset, 100 + offset]]),
            )
    export_research_field_for_runtime(source, scaffold, output)
    field = load_acoustic_field(output)
    assert field.evidence_level == "hypothesis_only"
    assert field.carrier_freq_hz == 500000.0
    assert field.metadata["formal_use_allowed"] is False
    assert field.metadata["source_research_field_sha256"]
    assert field.metadata["exposure_reference"]["source_pressure_kpa"] == 300.0
