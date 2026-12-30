"""Keep engineering perturbations separate from unverified subtype metadata.

A dossier can describe evidence for review. It is deliberately not a source of
model overrides. Even a complete dossier has no path to automatic activation.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from types import MappingProxyType

from .backend.neural import INTRINSIC_FIELD_INDEX, POPULATIONS
from .cohort import Registry, HOLDOUTS, _digest, _key
from .measurements import MEASUREMENTS
from .projection_identity import ProjectionIdentityRecord, projection_identity_gate
from .spec import FullNetworkManifest, finite

UNSPECIFIED = "SCA_unspecified"


def _scalars(values, allowed, label, *, bounds=None):
    if not isinstance(values, Mapping):
        raise ValueError(f"{label} must be a mapping")
    result = {}
    for key, value in values.items():
        if key not in allowed:
            raise ValueError(f"Unknown {label}: {key}")
        if not finite(value):
            raise ValueError(f"non-finite {label}")
        if bounds is not None and not bounds[0] <= value <= bounds[1]:
            raise ValueError(f"out-of-range {label}")
        result[key] = float(value)
    return MappingProxyType(result)


@dataclass(frozen=True)
class DiseaseProfile:
    """Named, copied synthetic interventions. Never a diagnosed mouse subtype."""

    name: str
    pathway_overrides: Mapping[str, float]
    evidence_label: str = "hypothesis"
    intrinsic_overrides: Mapping[str, Mapping[str, float]] | None = None

    def snapshot(self, manifest: FullNetworkManifest) -> DiseaseProfile:
        if (self.evidence_label != "hypothesis" or not isinstance(self.name, str)
                or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]{0,95}", self.name)):
            raise ValueError("only a named engineering hypothesis is allowed")
        compact = re.sub(r"[^a-z0-9]", "", self.name.casefold())
        if (re.search(r"sca(?:[0-9]|unspecified|$)", compact) or
                any(label in compact for label in ("mjd", "atxn", "confirmatory", "clinical",
                                               "validated", "healthy", "neutral", "patient", "transcriptom"))):
            raise ValueError("reserved subtype or evidence label in engineering hypothesis")
        paths = {p.backend_name: p for p in manifest.pathways}
        overrides = _scalars(self.pathway_overrides, paths, "pathway override", bounds=(0,100))
        for name, value in overrides.items():
            if paths[name].sign == "inactive" and value != 0:
                raise ValueError("inactive pathway activation")
        intrinsic = {} if self.intrinsic_overrides is None else self.intrinsic_overrides
        if not isinstance(intrinsic, Mapping):
            raise ValueError("intrinsic overrides must be a mapping")
        fields = {}
        for pop, params in intrinsic.items():
            if pop not in POPULATIONS or pop in {"Ia", "Skin"}:
                raise ValueError("unknown population or phase encoder")
            fields[pop] = _scalars(params, INTRINSIC_FIELD_INDEX, "intrinsic override field")
            if not fields[pop]:
                raise ValueError("empty intrinsic override")
        if not (fields or overrides):
            raise ValueError("empty disease hypothesis; omit profile to request a neutral condition")
        return DiseaseProfile(self.name, overrides, "hypothesis", MappingProxyType(fields))


def resolve_hypothesis(manifest, profiles, legacy):
    """A single provenance for both disease arms. No manifest-side overrides."""
    for value in (legacy, profiles):
        if value is not None and not isinstance(value, Mapping):
            raise ValueError("profile arguments must be mappings")
    if legacy and profiles:
        raise ValueError("cannot mix legacy and named disease overrides")
    if legacy:
        return DiseaseProfile("legacy_pathway", legacy).snapshot(manifest), "legacy_pathway_hypothesis"
    if profiles:
        if set(profiles) != {UNSPECIFIED} or type(profiles[UNSPECIFIED]) is not DiseaseProfile:
            raise ValueError("only an explicit SCA_unspecified engineering hypothesis is permitted")
        return profiles[UNSPECIFIED].snapshot(manifest), "named_hypothesis"
    return None, None


_META = frozenset({"species", "subtype", "model_line", "genotype", "genetic_background",
                   "genotype_method", "preparation", "nucleus", "laterality", "cell_class",
                   "identity_method", "source_locator", "source_sha256", "registry_sha256"})
_LISTS = ("training_subjects", "input_measurements", "holdout_animal_ids")
_V2_LIST = "projection_identity_sidecars"
_OPTIONS = {
    "species": {"Mus musculus"},
    "preparation": {"in_vivo", "terminal_slice", "ex_vivo", "synthetic"},
    "nucleus": {"Lat"},
    "laterality": {"left", "right", "bilateral"},
    "cell_class": {"glutamatergic", "gabaergic", "glycinergic", "mixed_inhibitory"},
}


@dataclass(frozen=True)
class IntakeReview:
    dossier_sha256: str
    evidence_label: str
    missing: tuple[str, ...]
    training_subjects: int
    training_samples: int
    holdout_ids: int
    status: str
    training_units: int
    measurement_rows: int
    identity_sidecars: int = 0
    identity_ready: bool = False

    def receipt(self):
        return dict(asdict(self), runtime_profile=UNSPECIFIED,
                    disease_status="unparameterized_neutral", automatic_activation=False,
                    original_payloads_verified=False, biological_validation=False,
                    measurement_values_verified=False, scope="declared_metadata_only",
                    source_inventory_matched=False, spike_policy_matched=False,
                    independent_origin_verified=False, recording_method_verified=False,
                    holdout_outcomes_read=False, animal_effect_estimated=False)


def _unique_keys(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON member")
        out[key] = value
    return out


def _exact(row, fields):
    if not isinstance(row, dict) or set(row) != set(fields):
        raise ValueError("unexpected or missing intake fields")


def _subjects(rows, registry, missing):
    subjects = set()
    for row in rows:
        _exact(row, ("animal_id", "age", "age_unit", "disease_stage"))
        owner = registry.cohort.require(row["animal_id"], split="train", condition="D_sham")
        if owner in subjects:
            raise ValueError("duplicate training subject")
        subjects.add(owner)
        if row["age"] is None and row["age_unit"] is None:
            missing.add("training_age")
        elif (not finite(row["age"]) or row["age"] <= 0 or
              row["age_unit"] not in ("days", "weeks", "months")):
            raise ValueError("age requires a positive number and its original unit")
        if row["disease_stage"] is None:
            missing.add("disease_stage")
        else:
            _key(row["disease_stage"])
    return subjects


def _training_inputs(rows, registry, subjects, preparation, missing):
    used, samples, owners, units = set(), set(), set(), set()
    for row in rows:
        _exact(row, ("animal_id", "sample_id", "measurement", "unit", "constraint",
                     "source_sha256"))
        sample, = registry.authorize("fit", [row["sample_id"]])
        owner = registry.cohort.require(row["animal_id"], split="train", condition="D_sham")
        if (owner not in subjects or sample.animal_id != owner or sample.preparation != preparation
                or sample.source_sha256 != _digest(row["source_sha256"])):
            raise ValueError("input origin, animal or preparation mismatch")
        metric = row["measurement"]
        spec = MEASUREMENTS.get(metric) if isinstance(metric, str) else None
        if spec is None or (sample.modality, row["unit"], row["constraint"]) != (
                spec.modality, spec.unit, spec.constraint):
            raise ValueError("unregistered measurement, unit or constraint")
        if sample.component != spec.component:
            raise ValueError("sample component missing or inconsistent with measurement")
        if (sample.sample_id, metric) in used:
            raise ValueError("duplicate sample and measurement")
        used.add((sample.sample_id, metric))
        owners.add(owner)
        samples.add(sample.sample_id)
        units.add((owner, _key(sample.unit_id)))
    if owners != subjects:
        missing.add("measurement_for_each_subject")
    return len(samples), len(units)


def _projection_identity_inputs(sidecars, measurements, registry, evidence_label, missing):
    """Validate sample-level identity metadata without admitting parameters.

    Version 2 intake declarations carry explicit identity sidecars. The
    sidecars are checked against the custodian registry and declared
    measurement rows. They never infer a pathway from EPSC/IPSC and never
    activate a disease profile.
    """
    if not isinstance(sidecars, list):
        raise ValueError("projection_identity_sidecars must be a list")
    if not sidecars:
        missing.add(_V2_LIST)
        return 0, False
    records = []
    by_sample = {}
    for payload in sidecars:
        if not isinstance(payload, dict):
            raise ValueError("projection identity sidecar must be an object")
        try:
            record = ProjectionIdentityRecord(**payload)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid projection identity sidecar: {exc}") from exc
        if record.sample_id in by_sample:
            raise ValueError("duplicate projection identity sidecar sample")
        if record.evidence_label != evidence_label:
            raise ValueError("projection identity evidence conflicts with intake")
        records.append(record)
        by_sample[record.sample_id] = record

    if type(registry) is not Registry:
        missing.add("projection_identity_registry")
        return len(records), False

    for record in records:
        sample = registry.resolve(record.sample_id)
        owner = registry.cohort.resolve(sample.animal_id)
        expected_unit = sample.unit_id or sample.sample_id
        if record.animal_id != sample.animal_id:
            raise ValueError("projection identity animal conflicts with registry")
        if _key(record.unit_id) != _key(expected_unit):
            raise ValueError("projection identity unit conflicts with registry")
        if record.source_sha256 != sample.source_sha256:
            raise ValueError("projection identity source digest conflicts with registry")
        if record.split != owner.split:
            raise ValueError("projection identity split conflicts with registry")
        if record.synaptic_component != sample.component:
            raise ValueError("projection identity component conflicts with registry")

    declared_samples = set()
    for row in measurements:
        sample = registry.resolve(row["sample_id"])
        declared_samples.add(sample.sample_id)
    if set(by_sample) != declared_samples:
        raise ValueError("projection identity sidecars must cover exactly the declared input samples")

    gate = projection_identity_gate(records)
    if not gate["coordinator_review_ready"]:
        missing.add("projection_identity_verification")
    return len(records), bool(gate["coordinator_review_ready"])


def load_subtype_intake(path: str | Path, *, registry: Registry | None = None) -> IntakeReview:
    """Read only a pre-screened dossier path. No verification of external files or holdout policy."""
    return _read_declaration(Path(path).read_bytes(), registry)[1]


def _read_declaration(encoded, registry, *, draft=False):
    """A draft is used internally only to create a separate source inventory."""
    if type(encoded) is not bytes:
        raise ValueError("metadata bytes required")
    row = json.loads(encoded.decode("utf-8"), object_pairs_hook=_unique_keys)
    schema = row.get("schema")
    is_v2 = schema == "lcn-subtype-intake/2"
    fields = _META.union(_LISTS, {"schema", "evidence_label"})
    if is_v2:
        fields = fields | {_V2_LIST}
    _exact(row, fields)
    if schema not in {"lcn-subtype-intake/1", "lcn-subtype-intake/2"} or not all(
            isinstance(row[k], list) for k in _LISTS):
        raise ValueError("wrong intake schema")
    if is_v2 and not isinstance(row[_V2_LIST], list):
        raise ValueError("projection identity sidecars must be a list")
    label = row["evidence_label"]
    if label not in ("pending", "synthetic", "public-neighbor", "animal"):
        raise ValueError("unsupported evidence label")
    missing = {k for k in _META if row[k] is None}
    missing.update(k for k in _LISTS if not row[k])
    for field in _META - missing:
        _key(row[field])
        if field in _OPTIONS and row[field] not in _OPTIONS[field]:
            raise ValueError(f"unsupported {field}")
    if label in {"synthetic", "pending"} and row["subtype"] is not None:
        raise ValueError("hypothetical or pending data cannot name a real subtype")
    if row["preparation"] == "synthetic" and label != "synthetic":
        raise ValueError("synthetic preparation cannot be upgraded")
    if row["subtype"] is not None and not re.fullmatch(r"SCA[0-9]+[A-Z]?", row["subtype"]):
        raise ValueError("unrecognized subtype syntax; leave unconfirmed diagnoses null")
    if draft:
        if row["source_sha256"] is not None or label == "pending":
            raise ValueError("source inventory requires a nonempty draft with a null source digest")
        _key(row["source_locator"])
    elif any(row[k] is not None for k in ("source_locator", "source_sha256")):
        _key(row["source_locator"])
        _digest(row["source_sha256"])
    if label != "pending" or any(row[k] for k in _LISTS) or row["registry_sha256"] is not None:
        if (type(registry) is not Registry or registry.cohort.evidence_label != label
                or label == "pending" or registry.sha256 != _digest(row["registry_sha256"])):
            raise ValueError("a matching cohort and registry are required")
        if not draft and {"source_locator", "source_sha256"}.intersection(missing):
            raise ValueError("documented origin required for records")
        if not draft:
            registry.check_development_sources(row["source_sha256"])
    subjects = _subjects(row["training_subjects"], registry, missing)
    samples, units = _training_inputs(row["input_measurements"], registry, subjects,
                                      row["preparation"], missing)
    identity_sidecars = 0
    identity_ready = False
    if is_v2:
        identity_sidecars, identity_ready = _projection_identity_inputs(
            row[_V2_LIST], row["input_measurements"], registry, label, missing)
    held = set()
    for name in row["holdout_animal_ids"]:
        animal = registry.cohort.resolve(name)
        if (animal.split not in HOLDOUTS or animal.condition != "D_sham"
                or animal.animal_id in subjects or animal.animal_id in held):
            raise ValueError("duplicate or invalid independent disease roster")
        held.add(animal.animal_id)
    status = ("synthetic_interface_only" if label=="synthetic" else
              "pending_metadata" if missing else "awaiting_independent_source_review")
    review = IntakeReview(dossier_sha256=sha256(encoded).hexdigest(), evidence_label=label,
                        missing=tuple(sorted(missing)), training_subjects=len(subjects),
                        training_samples=samples, holdout_ids=len(held), status=status,
                        training_units=units, measurement_rows=len(row["input_measurements"]),
                        identity_sidecars=identity_sidecars, identity_ready=identity_ready)
    return row, review, held
