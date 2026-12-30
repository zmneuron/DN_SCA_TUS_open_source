"""Fail-closed evidence contract for the missing MF/Granule to Golgi inputs."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite


REQUIRED_GOLGI_SOURCES = frozenset({"MF_L", "Granule_L"})


@dataclass(frozen=True)
class GolgiConnectionEvidence:
    """One source-specific connection record for a future Golgi reconstruction.

    The literature supports these connection categories, but does not supply
    current-project age, region, weights or delays.  All numeric values here
    therefore belong to an intake record and never modify the canonical graph
    by themselves.
    """

    source_population: str
    target_population: str
    connection_probability: float
    weight_nS: float
    delay_ms: float
    failure_rate: float
    species: str
    age_min_months: float
    age_max_months: float
    cerebellar_region: str
    temperature_C: float
    identity_method: str
    evidence_label: str
    source_locator: str
    source_sha256: str
    animal_count: int
    cell_count: int
    source_digest_verified: bool = False
    identity_verified: bool = False
    animal_level_holdout_verified: bool = False

    def __post_init__(self) -> None:
        if self.source_population not in REQUIRED_GOLGI_SOURCES:
            raise ValueError("unsupported Golgi source population")
        if self.target_population != "Golgi_L":
            raise ValueError("Golgi evidence target must be Golgi_L")
        values = (
            self.connection_probability, self.weight_nS, self.delay_ms,
            self.failure_rate, self.age_min_months, self.age_max_months,
            self.temperature_C,
        )
        if any(isinstance(value, bool) or not isfinite(float(value)) for value in values):
            raise ValueError("Golgi evidence values must be finite numbers")
        if not 0 <= self.connection_probability <= 1 or self.weight_nS < 0:
            raise ValueError("invalid Golgi connection probability or weight")
        if self.delay_ms <= 0 or not 0 <= self.failure_rate <= 1:
            raise ValueError("invalid Golgi delay or failure rate")
        if not 0 < self.age_min_months <= self.age_max_months:
            raise ValueError("invalid Golgi age range")
        if not -10 <= self.temperature_C <= 45:
            raise ValueError("Golgi temperature is outside the declared range")
        if self.species != "Mus musculus" or not self.cerebellar_region.strip():
            raise ValueError("Golgi species and region are required")
        if not self.identity_method.strip() or not self.source_locator.strip():
            raise ValueError("Golgi identity and source locator are required")
        if self.evidence_label not in {"pending", "public-neighbor", "animal"}:
            raise ValueError("unsupported Golgi evidence label")
        if (not isinstance(self.source_sha256, str) or len(self.source_sha256) != 64
                or any(char not in "0123456789abcdef" for char in self.source_sha256)):
            raise ValueError("source_sha256 must be a lowercase SHA-256 digest")
        if (type(self.animal_count) is not int or self.animal_count < 0
                or type(self.cell_count) is not int or self.cell_count < 0):
            raise ValueError("Golgi animal_count and cell_count must be non-negative integers")
        for flag in (self.source_digest_verified, self.identity_verified,
                     self.animal_level_holdout_verified):
            if type(flag) is not bool:
                raise ValueError("Golgi verification flags must be boolean")


def golgi_connection_gate(rows: tuple[GolgiConnectionEvidence, ...] | list[GolgiConnectionEvidence]):
    """Return a coordinator-only gate without changing the canonical manifest."""

    rows = tuple(rows)
    sources = [row.source_population for row in rows]
    unique_sources = set(sources)
    required_sources_present = unique_sources == set(REQUIRED_GOLGI_SOURCES) and len(rows) == 2
    no_duplicate_sources = len(sources) == len(unique_sources)
    if not rows:
        checks = {
            "required_sources_present": False,
            "no_duplicate_sources": True,
            "source_identity_verified": False,
            "source_digest_verified": False,
            "animal_level_holdout_verified": False,
            "age_region_consistent": False,
        }
        return {
            "schema": "golgi-connection-gate/1",
            "status": "blocked_missing_connection_parameters",
            "checks": checks,
            "coordinator_review_ready": False,
            # Coordinator review never grants permission to mutate the
            # canonical manifest.  Promotion is a separate, explicit action.
            "canonical_promotion_allowed": False,
            "automatic_activation": False,
            "biological_validation": False,
            "real_samples": 0,
            "animal_count": 0,
            "declared_animal_count": 0,
            "rows": [],
        }

    species = {row.species for row in rows}
    regions = {row.cerebellar_region for row in rows}
    age_low = max(row.age_min_months for row in rows)
    age_high = min(row.age_max_months for row in rows)
    checks = {
        "required_sources_present": required_sources_present,
        "no_duplicate_sources": no_duplicate_sources,
        "source_identity_verified": all(row.identity_verified for row in rows),
        "source_digest_verified": all(row.source_digest_verified for row in rows),
        "animal_level_holdout_verified": all(row.animal_level_holdout_verified for row in rows),
        "age_region_consistent": len(species) == 1 and len(regions) == 1 and age_low <= age_high,
    }
    ready = all(checks.values()) and all(row.evidence_label == "animal" for row in rows)
    return {
        "schema": "golgi-connection-gate/1",
        "status": "ready_for_coordinator_review" if ready else "blocked_missing_connection_parameters",
        "checks": checks,
        "coordinator_review_ready": ready,
        # Evidence intake and review are deliberately decoupled from graph
        # activation.  No intake record may authorize canonical promotion.
        "canonical_promotion_allowed": False,
        "automatic_activation": False,
        "biological_validation": False,
        "real_samples": 0,
        "animal_count": 0,
        "declared_animal_count": max(row.animal_count for row in rows),
        "rows": [asdict(row) for row in rows],
    }
