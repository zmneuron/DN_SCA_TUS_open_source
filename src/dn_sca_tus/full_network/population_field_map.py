"""Fail-closed intake for population-wise acoustic field maps.

The current TUS runner schedules one representative target.  This sidecar
records the minimum per-population exposure metadata needed before a future
runner can support a measured multi-target field.  It never converts the
user's mV output to pressure, changes a transfer row, or activates a route.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite

from .tus_bidirectional import ROUTE_ALLOWED_TARGETS


EVIDENCE_LABELS = frozenset({"pending", "synthetic", "cell_response", "animal"})


def _sha256(value: str) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "0123456789abcdef" for char in value
    )


@dataclass(frozen=True)
class PopulationFieldRecord:
    """One target-specific field exposure record for a declared route."""

    route: str
    target_population: str
    pressure_pa: float
    carrier_frequency_khz: float
    pulse_repetition_hz: float
    duty_cycle: float
    spatial_coverage_fraction: float
    field_locator: str
    registration_method: str
    source_sha256: str
    evidence_label: str = "pending"
    target_coverage_verified: bool = False
    timing_verified: bool = False
    source_digest_verified: bool = False
    individual_registration_verified: bool = False
    animal_level_holdout_verified: bool = False
    synthetic_opt_in: bool = False

    def __post_init__(self) -> None:
        if self.route not in ROUTE_ALLOWED_TARGETS:
            raise ValueError("field-map route is not declared")
        if self.target_population not in ROUTE_ALLOWED_TARGETS[self.route]:
            raise ValueError("field-map target is not declared by the route")
        values = (
            self.pressure_pa, self.carrier_frequency_khz,
            self.pulse_repetition_hz, self.duty_cycle,
            self.spatial_coverage_fraction,
        )
        if any(isinstance(value, bool) or not isfinite(float(value)) for value in values):
            raise ValueError("field-map values must be finite numbers")
        if self.pressure_pa < 0 or self.carrier_frequency_khz <= 0 or self.pulse_repetition_hz <= 0:
            raise ValueError("field-map acoustic values are outside the declared range")
        if not 0 < self.duty_cycle <= 1 or not 0 < self.spatial_coverage_fraction <= 1:
            raise ValueError("field-map fractions must be in (0, 1]")
        if not isinstance(self.field_locator, str) or not self.field_locator.strip():
            raise ValueError("field_locator is required")
        if not isinstance(self.registration_method, str) or not self.registration_method.strip():
            raise ValueError("registration_method is required")
        if not _sha256(self.source_sha256):
            raise ValueError("source_sha256 must be a lowercase SHA-256 digest")
        if self.evidence_label not in EVIDENCE_LABELS:
            raise ValueError("unsupported field-map evidence label")
        for flag in (
            self.target_coverage_verified, self.timing_verified,
            self.source_digest_verified, self.individual_registration_verified,
            self.animal_level_holdout_verified, self.synthetic_opt_in,
        ):
            if type(flag) is not bool:
                raise ValueError("field-map verification flags must be boolean")


def population_field_map_gate(
    rows: tuple[PopulationFieldRecord, ...] | list[PopulationFieldRecord],
    *,
    route: str,
):
    """Audit complete target coverage without granting runner admission."""

    rows = tuple(rows)
    if route not in ROUTE_ALLOWED_TARGETS:
        raise ValueError("field-map route is not declared")
    targets = [row.target_population for row in rows]
    required = set(ROUTE_ALLOWED_TARGETS[route])
    checks = {
        "nonempty": bool(rows),
        "route_consistent": all(row.route == route for row in rows),
        "required_targets_present": set(targets) == required,
        "no_duplicate_targets": len(targets) == len(set(targets)),
        "target_coverage_verified": all(row.target_coverage_verified for row in rows),
        "timing_verified": all(row.timing_verified for row in rows),
        "source_digest_verified": all(row.source_digest_verified for row in rows),
        "individual_registration_verified": all(
            row.individual_registration_verified for row in rows
        ),
        "animal_level_holdout_verified": all(
            row.animal_level_holdout_verified for row in rows
        ),
        "no_unapproved_synthetic": all(
            row.evidence_label != "synthetic" or row.synthetic_opt_in for row in rows
        ),
        "one_evidence_label": len({row.evidence_label for row in rows}) <= 1,
    }
    real_ready = all(checks.values()) and all(
        row.evidence_label in {"cell_response", "animal"} for row in rows
    )
    synthetic_ready = all(checks.values()) and all(
        row.evidence_label == "synthetic" for row in rows
    )
    ready = real_ready or synthetic_ready
    return {
        "schema": "population-field-map-gate/1",
        "route": route,
        "status": "ready_for_coordinator_review" if ready else "blocked_missing_population_field_map",
        "checks": checks,
        "coordinator_review_ready": ready,
        "parameter_admission_allowed": False,
        "runner_integration_allowed": False,
        "automatic_activation": False,
        "evidence_level": "metadata_only",
        "biological_validation": False,
        "real_samples": 0,
        "animal_count": 0,
        "rows": [asdict(row) for row in rows],
    }
