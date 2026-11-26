import json
from pathlib import Path

import pandas as pd

from scripts.research.audit_gse160471_mouse_subtypes import audit


def test_cell_level_audit_reproduces_prespecified_identity_direction():
    payload = audit()
    assert payload["study_design"]["cell_count"] == 2363
    assert payload["study_design"]["FACS_pool_count_observed"] == 6
    assert payload["study_design"]["animal_level_inference_allowed"] is False
    assert payload["prespecified_checks"] == {
        "exact_five_author_labels_present": True,
        "all_labels_present_in_all_three_nuclei": True,
        "article_Slc6a5_direction_reproduced": True,
    }
    assert payload["cell_type_summaries"]["i1"]["cell_count"] == 1401
    assert payload["cell_type_summaries"]["i2.1"]["cell_count"] == 675
    assert payload["cell_type_summaries"]["i3"]["cell_count"] == 111
    assert payload["identity_conclusions"]["i1_projection_identity_verified"] is False
    assert payload["identity_conclusions"]["DN_I_local_unique_mapping_available"] is False
    assert payload["identity_conclusions"]["ultrasound_response_inference_allowed"] is False


def test_audit_rejects_unregistered_author_label(tmp_path: Path):
    source = Path("research/open_data_v11_dn_inhibitory_subtypes/derived/GSE160471_mouse_VZ_prespecified_cells.csv")
    table = pd.read_csv(source)
    table.loc[0, "author_cell_type"] = "post_hoc_type"
    changed = tmp_path / "changed.csv"
    table.to_csv(changed, index=False)
    try:
        audit(changed)
    except ValueError as error:
        assert "author labels differ from preregistration" in str(error)
    else:
        raise AssertionError("unregistered author label was accepted")


def test_preregistration_forbids_pseudoreplication_and_functional_fit():
    contract = json.loads(
        Path("research/open_data_v11_dn_inhibitory_subtypes/metadata/GSE160471_cell_level_audit_preregistration.json").read_text(
            encoding="utf-8"
        )
    )
    assert contract["statistical_unit"]["animal_level_inference_allowed"] is False
    assert "cell_as_animal_pseudoreplication" in contract["forbidden_analyses"]
    assert "conductance_or_firing_parameter_fitting" in contract["forbidden_analyses"]
    assert "ultrasound_response_parameter_fitting" in contract["forbidden_analyses"]
