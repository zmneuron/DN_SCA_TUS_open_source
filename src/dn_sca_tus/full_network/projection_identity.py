"""Fail-closed sidecar contract for cell and projection identity metadata.

The sidecar records provenance needed to distinguish DN_E, local DN inhibition,
NO projection, Purkinje and mossy-fiber observations.  It never infers identity
from EPSC/IPSC labels and never activates a model pathway.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite

from .cohort import _key


CELL_IDENTITIES = frozenset({
    "unknown", "DN_E", "DN_I_local", "DN_I_NO", "PC", "MF", "Golgi",
    "Granule", "IO",
})
EVIDENCE_LABELS = frozenset({"animal", "public-neighbor", "synthetic"})
SPLITS = frozenset({"pilot", "train", "calibration", "internal_validation",
                    "held_out", "final_confirmatory"})
COMPONENTS = frozenset({"EPSC", "IPSC"})
HOLDOUTS = frozenset({"held_out", "final_confirmatory"})


def _sha256(value: str) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "0123456789abcdef" for char in value
    )


@dataclass(frozen=True)
class ProjectionIdentityRecord:
    sample_id: str
    animal_id: str
    unit_id: str
    cell_identity: str
    presynaptic_cell_class: str | None
    postsynaptic_cell_class: str | None
    projection_target: str | None
    projection_identity_method: str | None
    synaptic_component: str | None
    source_sha256: str
    evidence_label: str
    split: str
    source_locator: str
    species: str
    age_months: float
    cerebellar_region: str
    nucleus: str
    laterality: str
    preparation: str
    temperature_C: float
    recording_mode: str
    identity_verified: bool = False
    projection_verified: bool = False
    source_digest_verified: bool = False
    animal_level_holdout_verified: bool = False
    synthetic_opt_in: bool = False

    def __post_init__(self) -> None:
        for field in ("sample_id", "animal_id", "unit_id", "source_locator",
                      "cerebellar_region", "nucleus", "laterality",
                      "preparation", "recording_mode"):
            if not isinstance(getattr(self, field), str) or not getattr(self, field).strip():
                raise ValueError(f"{field} is required")
        if self.cell_identity not in CELL_IDENTITIES:
            raise ValueError("unsupported cell identity")
        if self.evidence_label not in EVIDENCE_LABELS:
            raise ValueError("unsupported evidence label")
        if self.split not in SPLITS:
            raise ValueError("unsupported data split")
        if self.species != "Mus musculus":
            raise ValueError("species must be Mus musculus")
        if isinstance(self.age_months, bool) or not isfinite(float(self.age_months)) or not 0 < self.age_months <= 36:
            raise ValueError("age_months is outside the declared range")
        if isinstance(self.temperature_C, bool) or not isfinite(float(self.temperature_C)) or not -10 <= self.temperature_C <= 45:
            raise ValueError("temperature_C is outside the declared range")
        if not _sha256(self.source_sha256):
            raise ValueError("source_sha256 must be a lowercase SHA-256 digest")
        if self.synaptic_component is not None and self.synaptic_component not in COMPONENTS:
            raise ValueError("synaptic_component must be EPSC, IPSC or null")
        if self.synaptic_component is not None:
            if not self.presynaptic_cell_class or not self.postsynaptic_cell_class:
                raise ValueError("synaptic component requires both cell identities")
        projection_identity_required = self.cell_identity in {"DN_I_NO", "PC", "MF"}
        if projection_identity_required and (not self.projection_target or not self.projection_identity_method):
            raise ValueError("named projection identity requires target and confirmation method")
        if self.projection_target is not None and not self.projection_identity_method:
            raise ValueError("projection_identity_method is required with projection_target")
        for flag in (self.identity_verified, self.projection_verified,
                     self.source_digest_verified, self.animal_level_holdout_verified,
                     self.synthetic_opt_in):
            if type(flag) is not bool:
                raise ValueError("verification flags must be boolean")


def projection_identity_gate(rows: tuple[ProjectionIdentityRecord, ...] | list[ProjectionIdentityRecord]):
    """Audit metadata readiness without granting parameter or pathway admission."""
    rows = tuple(rows)
    sample_ids = [row.sample_id for row in rows]
    by_unit: dict[str, set[str]] = {}
    by_animal: dict[str, set[str]] = {}
    for row in rows:
        by_unit.setdefault(row.unit_id, set()).add(row.cell_identity)
        by_animal.setdefault(row.animal_id, set()).add(row.split)
    checks = {
        "nonempty": bool(rows),
        "unique_sample_ids": len(sample_ids) == len(set(sample_ids)),
        "no_local_no_identity_conflict": all(
            not {"DN_I_local", "DN_I_NO"}.issubset(identities)
            for identities in by_unit.values()
        ),
        "no_train_holdout_animal_overlap": all(
            not (splits - HOLDOUTS) or not (splits & HOLDOUTS)
            for splits in by_animal.values()
        ),
        "identity_verified": all(row.identity_verified for row in rows),
        "projection_verified": all(row.projection_verified for row in rows),
        "source_digest_verified": all(row.source_digest_verified for row in rows),
        "animal_level_holdout_verified": all(row.animal_level_holdout_verified for row in rows),
        "no_unapproved_synthetic": all(
            row.evidence_label != "synthetic" or row.synthetic_opt_in for row in rows
        ),
    }
    ready = all(checks.values()) and all(row.evidence_label == "animal" for row in rows)
    return {
        "schema": "projection-identity-sidecar-gate/1",
        "status": "ready_for_coordinator_review" if ready else "blocked_missing_identity_provenance",
        "checks": checks,
        "coordinator_review_ready": ready,
        "parameter_admission_allowed": False,
        "automatic_activation": False,
        "evidence_level": "metadata_only",
        "biological_validation": False,
        "real_samples": 0,
        "animal_count": 0,
        "rows": [asdict(row) for row in rows],
    }


def validate_replay_identity(
    record: ProjectionIdentityRecord,
    *,
    sample_id: str,
    animal_id: str,
    unit_id: str,
    component: str,
    source_sha256: str,
    split: str,
    expected_postsynaptic: str | None = None,
) -> dict[str, object]:
    """Bind one measured current to an independently reviewed postsynaptic cell.

    This is a delivery contract only.  It does not infer a presynaptic pathway
    from EPSC/IPSC labels.  A named presynaptic class is accepted only when the
    sidecar also records an independently verified projection.
    """
    if type(record) is not ProjectionIdentityRecord:
        raise ValueError("animal replay requires a projection-identity sidecar")
    if record.evidence_label != "animal":
        raise ValueError("replay identity sidecar must be animal evidence")
    if record.sample_id != sample_id or _key(record.animal_id) != _key(animal_id):
        raise ValueError("replay identity sidecar conflicts with sample or animal")
    if _key(record.unit_id) != _key(unit_id) or record.split != split:
        raise ValueError("replay identity sidecar conflicts with unit or split")
    if record.synaptic_component != component:
        raise ValueError("replay identity sidecar conflicts with EPSC/IPSC component")
    if record.source_sha256 != source_sha256:
        raise ValueError("replay identity sidecar source digest differs from waveform")
    if not (record.identity_verified and record.source_digest_verified
            and record.animal_level_holdout_verified):
        raise ValueError("replay identity sidecar is not independently verified")
    if not record.postsynaptic_cell_class or record.cell_identity != record.postsynaptic_cell_class:
        raise ValueError("replay identity sidecar lacks a consistent postsynaptic identity")
    if expected_postsynaptic is not None and record.postsynaptic_cell_class != expected_postsynaptic:
        raise ValueError("replay target population conflicts with postsynaptic identity")
    if record.presynaptic_cell_class not in {None, "unknown"} and not record.projection_verified:
        raise ValueError("named presynaptic identity requires verified projection")
    return asdict(record)
