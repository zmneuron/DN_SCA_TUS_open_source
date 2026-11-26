from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from dn_sca_tus.mechanisms import (
    CELL_TYPES,
    HULL_DIMENSIONS,
    AcousticPoint,
    MechanismOutOfHullError,
    MechanismSchemaError,
    MechanisticConductances,
    legacy_membrane_derivative_mv_per_ms,
    load_mechanism_parameter_asset,
    mechanistic_currents,
    mechanistic_membrane_derivative_mv_per_ms,
    validate_independent_cell_assets,
    validate_mechanistic_protocol_payload,
    validate_zero_input_equivalence,
)


ROOT = Path(__file__).resolve().parents[2]
BASE_MODEL = ROOT / "legacy_runtime/cerebellar_models/nest_models/eglif_cond_alpha_multisyn_ca.nestml"
CANDIDATE_MODEL = (
    ROOT
    / "legacy_runtime/cerebellar_models/nest_models/eglif_cond_alpha_multisyn_ca_dn_tus.nestml"
)


def _mechanism(enabled: bool, maximum: float, reversal: float) -> dict[str, object]:
    return {
        "enabled": enabled,
        "max_conductance_ns": maximum,
        "reversal_mv": reversal,
        "onset_tau_ms": 2.0,
        "decay_tau_ms": 20.0,
        "lower_confidence_ns": max(0.0, maximum - 0.1),
        "upper_confidence_ns": maximum + 0.1,
    }


def _asset_payload(
    cell_type: str,
    *,
    family: str | None = None,
    evidence_level: str = "direct_experimental",
    status: str = "validated",
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "asset_type": "dn_tus_mechanism_parameters",
        "asset_id": f"asset-{cell_type}",
        "parameter_family_id": family or f"family-{cell_type}",
        "cell_type": cell_type,
        "evidence_level": evidence_level,
        "status": status,
        "source_ids": ["PMID:1", "PMID:2"],
        "evidence_hull": {
            "dimensions": list(HULL_DIMENSIONS),
            "points": [
                {
                    "pressure_kpa": 100.0,
                    "carrier_frequency_hz": 500000.0,
                    "prf_hz": 1000.0,
                    "duty_cycle_fraction": 0.1,
                    "pulse_width_ms": 0.1,
                    "train_duration_ms": 100.0,
                },
                {
                    "pressure_kpa": 300.0,
                    "carrier_frequency_hz": 500000.0,
                    "prf_hz": 1000.0,
                    "duty_cycle_fraction": 0.1,
                    "pulse_width_ms": 0.1,
                    "train_duration_ms": 100.0,
                },
            ],
        },
        "mechanisms": {
            "fast_excitatory": _mechanism(True, 1.0, 0.0),
            "potassium_us": _mechanism(True, 0.5, -80.0),
            "gaba_tonic": _mechanism(True, 0.25, -80.0),
        },
    }


def test_reference_currents_use_conductance_reversal_sign_convention():
    currents = mechanistic_currents(
        -60.0,
        MechanisticConductances(fast_ns=1.0, potassium_ns=2.0, gaba_tonic_ns=3.0),
    )
    assert currents.fast_pa == pytest.approx(60.0)
    assert currents.potassium_pa == pytest.approx(-40.0)
    assert currents.gaba_tonic_pa == pytest.approx(-60.0)
    assert currents.total_pa == pytest.approx(-40.0)


def test_zero_conductance_is_exactly_legacy_equivalent():
    validate_zero_input_equivalence()
    terms = (80.0, 0.0, -12.0, 4.0, 3.0, -1.0, 2.0, -5.0)
    legacy = legacy_membrane_derivative_mv_per_ms(
        membrane_mv=-63.0,
        leak_mv=-70.6,
        tau_m_ms=30.0,
        capacitance_pf=281.0,
        current_terms_pa=terms,
    )
    candidate = mechanistic_membrane_derivative_mv_per_ms(
        membrane_mv=-63.0,
        leak_mv=-70.6,
        tau_m_ms=30.0,
        capacitance_pf=281.0,
        current_terms_pa=terms,
    )
    assert candidate == legacy


def test_candidate_nestml_preserves_legacy_state_and_adds_recordables():
    base = BASE_MODEL.read_text(encoding="utf-8")
    candidate = CANDIDATE_MODEL.read_text(encoding="utf-8")
    state_block = base.split("    state:", 1)[1].split("    equations:", 1)[0]
    candidate_state_block = candidate.split("    state:", 1)[1].split("    equations:", 1)[0]
    assert candidate_state_block == state_block
    for equation in (
        "recordable inline I_fast pA = g_fast * (E_fast - V_m)",
        "recordable inline I_K_US pA = g_K_US * (E_K_US - V_m)",
        "recordable inline I_GABA_tonic pA = g_GABA_tonic * (E_GABA_tonic - V_m)",
        "recordable inline I_tus_mechanistic pA = I_fast + I_K_US + I_GABA_tonic",
        "I_stim pA <- continuous",
        "g_fast nS <- continuous",
        "g_K_US nS <- continuous",
        "g_GABA_tonic nS <- continuous",
    ):
        assert equation in candidate
    base_voltage = next(line.strip() for line in base.splitlines() if line.strip().startswith("V_m'"))
    candidate_voltage = next(
        line.strip() for line in candidate.splitlines() if line.strip().startswith("V_m'")
    )
    assert candidate_voltage.replace(
        " + I_fast + I_K_US + I_GABA_tonic", ""
    ) == base_voltage


def test_three_cell_assets_are_independent_formal_and_hull_bounded():
    assets = [load_mechanism_parameter_asset(_asset_payload(cell_type)) for cell_type in CELL_TYPES]
    indexed = validate_independent_cell_assets(assets, require_formal=True)
    assert set(indexed) == set(CELL_TYPES)
    inside = AcousticPoint(200.0, 500000.0, 1000.0, 0.1, 0.1, 100.0)
    outside = AcousticPoint(350.0, 500000.0, 1000.0, 0.1, 0.1, 100.0)
    indexed[CELL_TYPES[0]].evidence_hull.require_contains(inside)
    with pytest.raises(MechanismOutOfHullError):
        indexed[CELL_TYPES[0]].evidence_hull.require_contains(outside)


def test_shared_parameter_family_is_rejected():
    assets = [
        load_mechanism_parameter_asset(_asset_payload(cell_type, family="shared-family"))
        for cell_type in CELL_TYPES
    ]
    with pytest.raises(MechanismSchemaError, match="parameter family"):
        validate_independent_cell_assets(assets)


def test_hypothesis_asset_is_not_formal_ready():
    payload = _asset_payload(
        CELL_TYPES[0],
        evidence_level="hypothesis_only",
        status="blocked_hypothesis_only",
    )
    asset = load_mechanism_parameter_asset(payload)
    with pytest.raises(MechanismSchemaError, match="not formal-ready"):
        asset.require_formal_ready()


def test_experimental_zero_response_requires_all_mechanisms_disabled():
    payload = _asset_payload(CELL_TYPES[0], evidence_level="direct_experimental_zero_response")
    for mechanism in payload["mechanisms"].values():
        mechanism.update(
            {
                "enabled": False,
                "max_conductance_ns": 0.0,
                "lower_confidence_ns": 0.0,
                "upper_confidence_ns": 0.0,
            }
        )
    asset = load_mechanism_parameter_asset(payload)
    assert asset.formal_ready
    invalid = deepcopy(payload)
    invalid["mechanisms"]["fast_excitatory"]["enabled"] = True
    with pytest.raises(MechanismSchemaError, match="zero-response"):
        load_mechanism_parameter_asset(invalid)


def test_formal_protocol_rejects_legacy_current_but_research_mode_can_parse_it():
    formal_payload = {
        "schema_version": 2,
        "executor": "conductance_mechanisms",
        "mechanism_components": {"fast_excitatory": {"I_stim": 25.0}},
    }
    with pytest.raises(MechanismSchemaError, match="forbids"):
        validate_mechanistic_protocol_payload(formal_payload, formal=True)
    validate_mechanistic_protocol_payload(formal_payload, formal=False)
    with pytest.raises(MechanismSchemaError, match="schema_version"):
        validate_mechanistic_protocol_payload(
            {"schema_version": 1, "executor": "conductance_mechanisms"}, formal=True
        )


def test_asset_rejects_non_boolean_enabled_and_invalid_confidence_interval():
    payload = _asset_payload(CELL_TYPES[0])
    payload["mechanisms"]["fast_excitatory"]["enabled"] = "true"
    with pytest.raises(MechanismSchemaError, match="must be boolean"):
        load_mechanism_parameter_asset(payload)
    payload = _asset_payload(CELL_TYPES[0])
    payload["mechanisms"]["fast_excitatory"]["lower_confidence_ns"] = 2.0
    with pytest.raises(MechanismSchemaError, match="confidence interval"):
        load_mechanism_parameter_asset(payload)
