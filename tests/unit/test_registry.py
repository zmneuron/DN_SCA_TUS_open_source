from dn_sca_tus.config import EvidenceLevel
from dn_sca_tus.registry import load_registry


def test_registry_contains_required_models():
    registry = load_registry()
    original_models = {
        "mainline.normal",
        "mainline.normal_v2_candidate",
        "mainline.sca",
        "mainline.healthy_tus",
        "mainline.sca_tus_overlay",
        "stim_only.dn25",
        "stim_only.dn26",
        "dn_direct.dn27_dn30",
        "dn_direct.dn31_dn59",
    }
    assert original_models.issubset(registry)
    assert set(registry) == original_models | {
        "research.normal_v2_dn_tus_hypothesis",
        "research.normal_v2_dn_tus_mechanistic",
        "research.normal_v2_dn_tus_mechanistic_v2",
        "research.open_data_dn_tus_hypothesis_v1",
        "research.open_data_pc_dn_source_silenced_v1",
        "research.sca_state_regularized_ataxia_v1",
        "research.sca_state_pause_prone_sca1_v1",
    }
    assert registry["dn_direct.dn27_dn30"].evidence_level is EvidenceLevel.PROXY
    assert registry["dn_direct.dn31_dn59"].evidence_level is EvidenceLevel.BLOCKED
    assert (
        registry["research.normal_v2_dn_tus_hypothesis"].evidence_level
        is EvidenceLevel.HYPOTHESIS_ONLY
    )
    assert (
        registry["research.normal_v2_dn_tus_mechanistic"].evidence_level
        is EvidenceLevel.HYPOTHESIS_ONLY
    )
    assert (
        registry["research.open_data_dn_tus_hypothesis_v1"].evidence_level
        is EvidenceLevel.HYPOTHESIS_ONLY
    )
    assert registry["research.open_data_dn_tus_hypothesis_v1"].raw[
        "open_data_constraint_assets"
    ]
    assert registry["research.open_data_pc_dn_source_silenced_v1"].raw["sim_param_overrides"] == {
        "w__purkinje_to_dn_excitatory_glutamatergic": 0.0
    }
    assert (
        registry["research.sca_state_regularized_ataxia_v1"].evidence_level
        is EvidenceLevel.HYPOTHESIS_ONLY
    )
    assert (
        registry["research.sca_state_pause_prone_sca1_v1"].evidence_level
        is EvidenceLevel.HYPOTHESIS_ONLY
    )
    assert registry["research.sca_state_pause_prone_sca1_v1"].raw["sim_param_overrides"] == {
        "w__purkinje_to_dn_excitatory_glutamatergic": -1.2
    }


def test_every_model_has_claim_boundaries_and_assets():
    for entry in load_registry().values():
        assert entry.prohibited_claims
        assert entry.assets
