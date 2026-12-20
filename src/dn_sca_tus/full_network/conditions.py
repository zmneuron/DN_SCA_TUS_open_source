from __future__ import annotations

"""Condition construction for one fixed network scaffold."""

from dataclasses import dataclass
from typing import Mapping

from .spec import CONDITIONS, FullNetworkManifest


@dataclass(frozen=True)
class ConditionRun:
    name: str
    disease_profile: str
    tus_route: str
    population_counts: Mapping[str, int]
    parameter_overrides: Mapping[str, float]
    scaffold_id: str


def make_condition_run(manifest: FullNetworkManifest, condition_name: str) -> ConditionRun:
    manifest.validate()
    if condition_name not in CONDITIONS:
        raise ValueError(f"unknown condition: {condition_name}")
    condition = next(condition for condition in manifest.conditions if condition.name == condition_name)
    return ConditionRun(
        name=condition.name,
        disease_profile=condition.disease_profile,
        tus_route=condition.tus_route,
        population_counts=dict(manifest.population_counts),
        parameter_overrides=dict(condition.parameter_overrides),
        scaffold_id=f"{manifest.model_id}:{manifest.version}:{manifest.scaffold_sha256}",
    )


def assert_same_scaffold(manifest: FullNetworkManifest) -> None:
    """Reject a condition set that changes population counts or graph identity."""

    runs = [make_condition_run(manifest, condition.name) for condition in manifest.conditions]
    if not runs:
        raise ValueError("no condition runs")
    reference = runs[0]
    for run in runs[1:]:
        if run.population_counts != reference.population_counts or run.scaffold_id != reference.scaffold_id:
            raise ValueError(f"condition {run.name} does not use the shared scaffold")
