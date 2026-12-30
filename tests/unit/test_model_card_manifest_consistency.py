from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _manifest():
    return json.loads((ROOT / "src/dn_sca_tus/full_network/manifest_v2.json").read_text())


def test_model_card_lists_current_reduced_scaffold_counts_and_populations():
    manifest = _manifest()
    card = (ROOT / "MODEL_CARD.md").read_text()
    assert len(manifest["populations"]) == 22
    assert sum(row["count"] for row in manifest["populations"]) == 2576
    assert "2,576 simulated units" in card
    for row in manifest["populations"]:
        assert f'`{row["name"]}`' in card
        assert str(row["count"]) in card


def test_model_card_matches_current_graph_and_evidence_boundary():
    manifest = _manifest()
    card = (ROOT / "MODEL_CARD.md").read_text()
    assert manifest["dynamic_backend_pathways"] == 50
    assert sum(row["edge_count"] for row in manifest["pathways"]) == 70876
    assert manifest["registered_core_pathways"] == 20
    assert manifest["registered_core_edges"] == 46540
    assert "50 dynamic pathways with 70,876 generated" in card
    assert "20 registered core pathways with 46,540 registered core edges" in card
    assert manifest["disease_profile"] == "SCA_unspecified"
    assert manifest["animal_count"] == 0
    assert manifest["real_samples"] == 0
    assert manifest["biological_validation"] is False
    assert "engineering_only" in card
    assert "cannot support treatment-dose" in card


def test_model_card_conditions_and_routes_match_manifest():
    manifest = _manifest()
    card = (ROOT / "MODEL_CARD.md").read_text()
    for name in ("H_sham", "H_TUS", "D_sham", "D_TUS"):
        assert name in card
    for route in ("sham", "direct_lcn", "sensory_auditory", "off_focus"):
        assert route in card
        assert any(row["route"] == route for row in manifest["tus_routes"])
