from pathlib import Path

import pytest

import dn_sca_tus.optimization.engine as engine
from dn_sca_tus.optimization import (
    FAILED_NO_FEASIBLE_SOLUTION,
    BaselineMutationError,
    LayerOptimizationRequest,
    ObjectiveEvaluation,
    OptimizationLayer,
    build_layer_contract,
    capture_normal_v2_snapshot,
    optimize_hierarchy,
    optimize_layer,
)


def _snapshot(tmp_path: Path):
    baseline = tmp_path / "normal_v2.json"
    baseline.write_text('{"frozen": true}', encoding="utf-8")
    return capture_normal_v2_snapshot(root=tmp_path, relative_paths=[baseline.name])


def test_global_then_local_optimizer_accepts_injected_objective(tmp_path: Path):
    contract = build_layer_contract(
        "field",
        {"transducer_x_mm": (-2.0, 2.0)},
        max_rounds=2,
        evidence_mode="hypothesis_only",
    )

    def objective(parameters):
        residual = parameters["transducer_x_mm"] - 0.75
        return ObjectiveEvaluation(
            loss=residual**2,
            residuals=(residual,),
            feasible=abs(residual) < 1e-5,
            failure_reasons=() if abs(residual) < 1e-5 else ("focus_outside_dn",),
            metrics={"centroid_error_mm": abs(residual)},
        )

    result = optimize_layer(
        LayerOptimizationRequest(
            contract=contract,
            initial_parameters={"transducer_x_mm": 0.0},
            objective=objective,
            baseline_snapshot=_snapshot(tmp_path),
            seed=7,
            differential_evolution_maxiter=2,
            least_squares_max_nfev=30,
        )
    )
    assert result.status == "passed"
    assert result.parameters["transducer_x_mm"] == pytest.approx(0.75, abs=1e-5)
    assert result.rounds[0].optimizer == (
        "scipy.differential_evolution",
        "scipy.least_squares",
    )
    assert result.evidence_mode == "hypothesis_only"


def test_no_feasible_solution_stops_after_three_rounds(tmp_path: Path):
    contract = build_layer_contract(
        "protocol",
        {"pressure_kpa": (100.0, 200.0)},
        max_rounds=3,
    )

    def objective(parameters):
        return ObjectiveEvaluation(
            loss=1.0 + parameters["pressure_kpa"] / 1000.0,
            residuals=(1.0,),
            feasible=False,
            failure_reasons=("outside_experimental_convex_hull",),
        )

    result = optimize_layer(
        LayerOptimizationRequest(
            contract=contract,
            initial_parameters={"pressure_kpa": 150.0},
            objective=objective,
            baseline_snapshot=_snapshot(tmp_path),
            seed=8,
            differential_evolution_maxiter=1,
            least_squares_max_nfev=2,
        )
    )
    assert result.status == FAILED_NO_FEASIBLE_SOLUTION
    assert len(result.rounds) == 3
    assert result.failure_reasons == ("outside_experimental_convex_hull",)
    assert result.to_dict()["status"] == FAILED_NO_FEASIBLE_SOLUTION


def test_optimizer_detects_objective_mutating_frozen_baseline(tmp_path: Path):
    baseline = tmp_path / "normal_v2.json"
    baseline.write_text('{"frozen": true}', encoding="utf-8")
    snapshot = capture_normal_v2_snapshot(root=tmp_path, relative_paths=[baseline.name])
    contract = build_layer_contract("network", {"dn_e__adapter_scale": (0.5, 1.5)})

    def objective(parameters):
        baseline.write_text('{"frozen": false}', encoding="utf-8")
        return (parameters["dn_e__adapter_scale"] - 1.0) ** 2

    with pytest.raises(BaselineMutationError):
        optimize_layer(
            LayerOptimizationRequest(
                contract=contract,
                initial_parameters={"dn_e__adapter_scale": 1.0},
                objective=objective,
                baseline_snapshot=snapshot,
                differential_evolution_maxiter=1,
                least_squares_max_nfev=2,
            )
        )


def test_hierarchy_stops_at_first_failed_layer(monkeypatch, tmp_path: Path):
    snapshot = _snapshot(tmp_path)
    layers = [OptimizationLayer.FIELD, OptimizationLayer.RESPONSE, OptimizationLayer.PROTOCOL]
    parameters = [
        "source_pressure_kpa",
        "dn_e__during_current_pa",
        "pressure_kpa",
    ]
    requests = [
        LayerOptimizationRequest(
            contract=build_layer_contract(layer, {parameter: (0.0, 1.0)}),
            initial_parameters={parameter: 0.5},
            objective=lambda values: 0.0,
            baseline_snapshot=snapshot,
        )
        for layer, parameter in zip(layers, parameters, strict=True)
    ]
    called = []

    def fake_optimize(request):
        called.append(request.contract.layer)
        status = "passed" if request.contract.layer is OptimizationLayer.FIELD else FAILED_NO_FEASIBLE_SOLUTION
        return engine.LayerOptimizationResult(
            status=status,
            layer=request.contract.layer,
            parameters=request.initial_parameters,
            loss=0.0 if status == "passed" else 1.0,
            rounds=(),
            failure_reasons=() if status == "passed" else ("blocked",),
            baseline_sha256=snapshot.combined_sha256,
            evidence_mode="formal",
        )

    monkeypatch.setattr(engine, "optimize_layer", fake_optimize)
    result = optimize_hierarchy(requests)
    assert result.status == FAILED_NO_FEASIBLE_SOLUTION
    assert result.failed_layer is OptimizationLayer.RESPONSE
    assert called == [OptimizationLayer.FIELD, OptimizationLayer.RESPONSE]


def test_hierarchy_rejects_out_of_order_layers(tmp_path: Path):
    snapshot = _snapshot(tmp_path)
    request = LayerOptimizationRequest(
        contract=build_layer_contract("network", {"dn_e__adapter_scale": (0.5, 1.5)}),
        initial_parameters={"dn_e__adapter_scale": 1.0},
        objective=lambda parameters: 0.0,
        baseline_snapshot=snapshot,
    )
    with pytest.raises(ValueError, match="field, response, protocol, network order"):
        optimize_hierarchy([request])
