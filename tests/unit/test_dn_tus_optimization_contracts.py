from pathlib import Path

import pytest

from dn_sca_tus.optimization import (
    MAX_OPTIMIZATION_ROUNDS,
    OptimizationContractError,
    OptimizationLayer,
    allowed_parameters,
    build_layer_contract,
    capture_normal_v2_snapshot,
)


@pytest.mark.parametrize(
    ("layer", "parameter"),
    [
        ("field", "transducer_x_mm"),
        ("response", "dn_e__during_current_pa"),
        ("protocol", "duty_cycle_fraction"),
        ("network", "dn_i_no__post_effect_tau_ms"),
    ],
)
def test_each_layer_accepts_only_its_whitelisted_parameters(layer: str, parameter: str):
    contract = build_layer_contract(layer, {parameter: (0.0, 1.0)})
    assert contract.layer is OptimizationLayer(layer)
    assert contract.parameter_names == (parameter,)


def test_normal_v2_parameters_are_not_optimization_parameters():
    with pytest.raises(OptimizationContractError, match="not allowed"):
        build_layer_contract(
            "network",
            {"I_e__dn_excitatory_glutamatergic": (100.0, 260.0)},
        )


def test_public_whitelist_query_is_layer_specific():
    assert "source_pressure_kpa" in allowed_parameters("field")
    assert "source_pressure_kpa" not in allowed_parameters("network")
    assert "dn_e__adapter_scale" in allowed_parameters("network")


def test_contract_rejects_more_than_three_rounds():
    with pytest.raises(OptimizationContractError, match="max_rounds"):
        build_layer_contract(
            "field",
            {"source_pressure_kpa": (100.0, 500.0)},
            max_rounds=MAX_OPTIMIZATION_ROUNDS + 1,
        )


def test_contract_requires_exact_bounded_parameter_set():
    contract = build_layer_contract(
        "protocol",
        {
            "pressure_kpa": (100.0, 500.0),
            "prf_hz": (100.0, 1000.0),
        },
    )
    with pytest.raises(OptimizationContractError, match="missing=prf_hz"):
        contract.validate_parameters({"pressure_kpa": 250.0})
    with pytest.raises(OptimizationContractError, match="outside allowed bounds"):
        contract.validate_parameters({"pressure_kpa": 600.0, "prf_hz": 500.0})


def test_normal_v2_snapshot_is_stable_and_machine_readable():
    snapshot = capture_normal_v2_snapshot()
    snapshot.verify()
    payload = snapshot.to_dict()
    assert len(payload["combined_sha256"]) == 64
    assert "models/mainline/normal_v2_parameters.json" in payload["file_hashes"]
    assert "assets/scaffolds/dentate_nucleus_normal_v2.hdf5" in payload["file_hashes"]


def test_snapshot_detects_mutation(tmp_path: Path):
    baseline = tmp_path / "baseline.json"
    baseline.write_text('{"value": 1}', encoding="utf-8")
    snapshot = capture_normal_v2_snapshot(root=tmp_path, relative_paths=["baseline.json"])
    baseline.write_text('{"value": 2}', encoding="utf-8")
    with pytest.raises(RuntimeError, match="Frozen normal V2 baseline changed"):
        snapshot.verify()
