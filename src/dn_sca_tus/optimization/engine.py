from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.optimize import differential_evolution, least_squares

from .baseline import BaselineMutationError, NormalV2Snapshot
from .contracts import LayerOptimizationContract, OptimizationLayer


FAILED_NO_FEASIBLE_SOLUTION = "failed_no_feasible_solution"


@dataclass(frozen=True)
class ObjectiveEvaluation:
    loss: float
    residuals: tuple[float, ...] = ()
    feasible: bool | None = None
    failure_reasons: tuple[str, ...] = ()
    metrics: Mapping[str, float] = field(default_factory=dict)


ObjectiveResult = float | ObjectiveEvaluation
Objective = Callable[[Mapping[str, float]], ObjectiveResult]


@dataclass(frozen=True)
class OptimizationRound:
    round_index: int
    global_loss: float
    local_loss: float
    parameters: Mapping[str, float]
    feasible: bool
    failure_reasons: tuple[str, ...]
    optimizer: tuple[str, ...] = (
        "scipy.differential_evolution",
        "scipy.least_squares",
    )


@dataclass(frozen=True)
class LayerOptimizationResult:
    status: str
    layer: OptimizationLayer
    parameters: Mapping[str, float]
    loss: float
    rounds: tuple[OptimizationRound, ...]
    failure_reasons: tuple[str, ...]
    baseline_sha256: str
    evidence_mode: str

    @property
    def succeeded(self) -> bool:
        return self.status == "passed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "status": self.status,
            "layer": self.layer.value,
            "parameters": dict(self.parameters),
            "loss": self.loss,
            "rounds": [
                {
                    "round_index": row.round_index,
                    "global_loss": row.global_loss,
                    "local_loss": row.local_loss,
                    "parameters": dict(row.parameters),
                    "feasible": row.feasible,
                    "failure_reasons": list(row.failure_reasons),
                    "optimizer": list(row.optimizer),
                }
                for row in self.rounds
            ],
            "failure_reasons": list(self.failure_reasons),
            "baseline_sha256": self.baseline_sha256,
            "evidence_mode": self.evidence_mode,
        }


@dataclass(frozen=True)
class LayerOptimizationRequest:
    contract: LayerOptimizationContract
    initial_parameters: Mapping[str, float]
    objective: Objective
    baseline_snapshot: NormalV2Snapshot
    seed: int = 26071600
    feasibility_tolerance: float = 1e-8
    differential_evolution_maxiter: int = 20
    least_squares_max_nfev: int = 200

    def __post_init__(self) -> None:
        if self.feasibility_tolerance < 0:
            raise ValueError("feasibility_tolerance must be non-negative")
        if self.differential_evolution_maxiter < 1 or self.least_squares_max_nfev < 1:
            raise ValueError("Optimizer iteration limits must be positive")


@dataclass(frozen=True)
class HierarchicalOptimizationResult:
    status: str
    layer_results: tuple[LayerOptimizationResult, ...]
    failed_layer: OptimizationLayer | None
    baseline_sha256: str


def _normalize_evaluation(result: ObjectiveResult, tolerance: float) -> ObjectiveEvaluation:
    if isinstance(result, ObjectiveEvaluation):
        loss = float(result.loss)
        residuals = tuple(float(value) for value in result.residuals)
        metrics = {name: float(value) for name, value in result.metrics.items()}
        reasons = tuple(str(reason) for reason in result.failure_reasons)
        explicit_feasible = result.feasible
    else:
        loss = float(result)
        residuals = ()
        metrics = {}
        reasons = ()
        explicit_feasible = None
    if not np.isfinite(loss) or any(not np.isfinite(value) for value in residuals):
        return ObjectiveEvaluation(
            loss=float("inf"),
            residuals=(1e12,),
            feasible=False,
            failure_reasons=tuple(dict.fromkeys((*reasons, "non_finite_objective"))),
            metrics=metrics,
        )
    if not residuals:
        residuals = (float(np.sqrt(max(loss, 0.0))),)
    feasible = bool(explicit_feasible) if explicit_feasible is not None else loss <= tolerance
    if not feasible and not reasons:
        reasons = ("objective_outside_acceptance_range",)
    return ObjectiveEvaluation(
        loss=loss,
        residuals=residuals,
        feasible=feasible,
        failure_reasons=reasons,
        metrics=metrics,
    )


def optimize_layer(request: LayerOptimizationRequest) -> LayerOptimizationResult:
    contract = request.contract
    initial = contract.validate_parameters(request.initial_parameters)
    request.baseline_snapshot.verify()
    names = contract.parameter_names
    bounds = [
        (contract.parameter_bounds[name].lower, contract.parameter_bounds[name].upper)
        for name in names
    ]
    current = np.asarray([initial[name] for name in names], dtype=float)
    rounds: list[OptimizationRound] = []
    best_evaluation = ObjectiveEvaluation(loss=float("inf"), feasible=False)
    best_parameters = dict(initial)

    def parameters_from_vector(vector: Sequence[float]) -> dict[str, float]:
        return {name: float(value) for name, value in zip(names, vector, strict=True)}

    def evaluate(vector: Sequence[float]) -> ObjectiveEvaluation:
        request.baseline_snapshot.verify()
        try:
            evaluation = _normalize_evaluation(
                request.objective(parameters_from_vector(vector)),
                request.feasibility_tolerance,
            )
        except BaselineMutationError:
            raise
        except Exception as exc:
            evaluation = ObjectiveEvaluation(
                loss=float("inf"),
                residuals=(1e12,),
                feasible=False,
                failure_reasons=(f"objective_error:{type(exc).__name__}",),
            )
        request.baseline_snapshot.verify()
        return evaluation

    for round_index in range(1, contract.max_rounds + 1):
        global_result = differential_evolution(
            lambda vector: evaluate(vector).loss,
            bounds,
            x0=current,
            seed=request.seed + round_index - 1,
            maxiter=request.differential_evolution_maxiter,
            polish=False,
            updating="immediate",
        )
        global_evaluation = evaluate(global_result.x)
        local_result = least_squares(
            lambda vector: np.asarray(evaluate(vector).residuals, dtype=float),
            global_result.x,
            bounds=np.asarray(bounds, dtype=float).T,
            max_nfev=request.least_squares_max_nfev,
        )
        local_evaluation = evaluate(local_result.x)
        if global_evaluation.loss < local_evaluation.loss:
            selected_vector = np.asarray(global_result.x, dtype=float)
            selected_evaluation = global_evaluation
        else:
            selected_vector = np.asarray(local_result.x, dtype=float)
            selected_evaluation = local_evaluation
        selected_parameters = parameters_from_vector(selected_vector)
        rounds.append(
            OptimizationRound(
                round_index=round_index,
                global_loss=global_evaluation.loss,
                local_loss=local_evaluation.loss,
                parameters=selected_parameters,
                feasible=bool(selected_evaluation.feasible),
                failure_reasons=selected_evaluation.failure_reasons,
            )
        )
        if selected_evaluation.loss < best_evaluation.loss:
            best_evaluation = selected_evaluation
            best_parameters = selected_parameters
        if selected_evaluation.feasible:
            request.baseline_snapshot.verify()
            return LayerOptimizationResult(
                status="passed",
                layer=contract.layer,
                parameters=selected_parameters,
                loss=selected_evaluation.loss,
                rounds=tuple(rounds),
                failure_reasons=(),
                baseline_sha256=request.baseline_snapshot.combined_sha256,
                evidence_mode=contract.evidence_mode,
            )
        current = selected_vector

    request.baseline_snapshot.verify()
    reasons = tuple(
        dict.fromkeys(
            reason
            for row in rounds
            for reason in row.failure_reasons
        )
    ) or ("no_parameter_set_satisfied_acceptance_constraints",)
    return LayerOptimizationResult(
        status=FAILED_NO_FEASIBLE_SOLUTION,
        layer=contract.layer,
        parameters=best_parameters,
        loss=best_evaluation.loss,
        rounds=tuple(rounds),
        failure_reasons=reasons,
        baseline_sha256=request.baseline_snapshot.combined_sha256,
        evidence_mode=contract.evidence_mode,
    )


def optimize_hierarchy(
    requests: Sequence[LayerOptimizationRequest],
) -> HierarchicalOptimizationResult:
    if not requests:
        raise ValueError("At least one layer optimization request is required")
    expected_order = [
        OptimizationLayer.FIELD,
        OptimizationLayer.RESPONSE,
        OptimizationLayer.PROTOCOL,
        OptimizationLayer.NETWORK,
    ]
    observed_order = [request.contract.layer for request in requests]
    if observed_order != expected_order[: len(observed_order)]:
        raise ValueError("Optimization layers must run in field, response, protocol, network order")
    baseline_hashes = {request.baseline_snapshot.combined_sha256 for request in requests}
    if len(baseline_hashes) != 1:
        raise ValueError("All optimization layers must use the same frozen normal V2 baseline")
    results: list[LayerOptimizationResult] = []
    for request in requests:
        result = optimize_layer(request)
        results.append(result)
        if not result.succeeded:
            return HierarchicalOptimizationResult(
                status=FAILED_NO_FEASIBLE_SOLUTION,
                layer_results=tuple(results),
                failed_layer=result.layer,
                baseline_sha256=result.baseline_sha256,
            )
    return HierarchicalOptimizationResult(
        status="passed",
        layer_results=tuple(results),
        failed_layer=None,
        baseline_sha256=next(iter(baseline_hashes)),
    )
