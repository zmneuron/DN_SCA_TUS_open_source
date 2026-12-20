"""Shared animal registry and prospective, mouse-weighted prediction audit.

The registry is a custodian-side crosswalk, never a model feature matrix.
Only declared provenance can be checked locally. The ledger needs independent
access control and a separately retained freeze digest for real deployments.
No return value establishes animal-confirmatory evidence.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass, is_dataclass, replace
import hashlib
import json
import math
from numbers import Real
from pathlib import Path
import re
from statistics import median
from types import MappingProxyType
import unicodedata

from .spec import CONDITIONS
from .custody import (Custody, disclosure_policy, finish, persist, progression, reserve,
                      write_once as _write_once)


SPLITS = frozenset({"pilot", "train", "calibration", "internal_validation",
                    "held_out", "final_confirmatory"})
HOLDOUTS = frozenset({"held_out", "final_confirmatory"})
EVIDENCE = frozenset({"pending", "animal", "synthetic", "public-neighbor",
                      "engineering", "hypothesis"})
PREPARATIONS = frozenset({"terminal_slice", "in_vivo", "ex_vivo", "behavior",
                          "synthetic", "phantom", "pending"})
IDENTITY = frozenset({"confirmed", "unconfirmed", "uncertain", "failed", "pending"})
MISSING = frozenset({"missing", "silent", "failed", "refused", "incomplete",
                     "not_collected", "qc_failed", "not_estimable", "pending"})
_ACTIONS = {"pilot": "pilot", "fit": "train", "preprocess": "train",
            "calibrate": "calibration", "select": "internal_validation"}
_UNKNOWN = {"", "none", "null", "nan", "n/a", "na", "unknown", "pending", "?", "-"}


def _key(value: str) -> str:
    """Never infer a match from a shared numeric suffix or token similarity."""
    if not isinstance(value, str):
        raise ValueError("identifier must be a string")
    normalized = unicodedata.normalize("NFKC", value).strip().casefold()
    if normalized in _UNKNOWN or not normalized.isprintable():
        raise ValueError("missing or invalid identifier")
    return normalized


def _digest(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch("[a-fA-F0-9]{64}", value):
        raise ValueError("expected SHA-256 digest")
    return value.lower()


def _encode(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


def _sha(value: object) -> str:
    return hashlib.sha256(_encode(value)).hexdigest()


def _number(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError("finite numeric value required")
    return float(value)


@dataclass(frozen=True)
class Animal:
    animal_id: str
    litter_id: str
    split: str
    condition: str
    batch_id: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Sample:
    """One independent sample, with a digest of its own source payload.

    Summarize repeated events/frames within this unit before submitting an
    outcome. Multiple endpoints may reference this same sample ID.
    """
    sample_id: str
    animal_id: str
    modality: str
    preparation: str
    source_sha256: str
    identity_status: str = "pending"
    evidence_label: str = "synthetic"
    unit_id: str | None = None
    component: str | None = None
    original_sha256: str | None = None


@dataclass(frozen=True)
class Cohort(Mapping[str, str]):
    """One authorized split per animal and litter across all modalities."""

    animals: tuple[Animal, ...]
    evidence_label: str = "synthetic"

    def __post_init__(self):
        if self.evidence_label not in EVIDENCE:
            raise ValueError("invalid or unsupported evidence label")
        index, litters, names = {}, {}, []
        frozen = []
        for animal in self.animals:
            if not isinstance(animal, Animal) or isinstance(animal.aliases, str):
                raise ValueError("expected Animal with a sequence of aliases")
            animal = replace(animal, aliases=tuple(animal.aliases))
            if animal.split not in SPLITS or animal.condition not in CONDITIONS:
                raise ValueError("unknown split or condition")
            _key(animal.batch_id)
            litter = _key(animal.litter_id)
            if litters.setdefault(litter, animal.split) != animal.split:
                raise ValueError("litter crosses splits")
            for name in (animal.animal_id,) + animal.aliases:
                key = _key(name)
                if key in index:
                    raise ValueError("duplicate animal ID or alias")
                index[key] = animal
                names.append(name)
            frozen.append(animal)
        object.__setattr__(self, "animals", tuple(frozen))
        object.__setattr__(self, "_names", tuple(names))
        object.__setattr__(self, "_index", MappingProxyType(index))

    def __iter__(self):
        return iter(self._names)

    def __len__(self):
        # Mapping length counts registered names, including aliases.
        return len(self._names)

    def __getitem__(self, key):
        return self._index[_key(key)].split

    def resolve(self, animal_id: str) -> Animal:
        try:
            return self._index[_key(animal_id)]
        except KeyError as exc:
            raise ValueError("unregistered animal ID") from exc

    def split_for(self, animal_id: str) -> str:
        return self.resolve(animal_id).split

    def animal_splits(self) -> Mapping[str, str]:
        return MappingProxyType(dict(self))

    def require(self, animal_id: str, *, split: str, condition: str | None = None) -> str:
        animal = self.resolve(animal_id)
        if split != animal.split or (condition is not None and condition != animal.condition):
            raise ValueError("row split or condition conflicts with registry")
        return animal.animal_id

    def partition(self, rows: Iterable, *, key: str = "animal_id") -> dict[str, tuple]:
        """Validate metadata, canonicalize IDs and route rows without granting fit access."""
        groups = defaultdict(list)
        for row in rows:
            fields = row if isinstance(row, Mapping) else vars(row)
            animal = self.resolve(fields.get(key))
            for field in {"animal_id", "mouse_id"}.intersection(fields):
                if self.resolve(fields[field]) != animal:
                    raise ValueError("conflicting row animal IDs")
            for field in ("split", "condition", "evidence_label", "litter_id", "batch_id"):
                expected = self.evidence_label if field == "evidence_label" else getattr(animal, field)
                if field in fields and fields[field] != expected:
                    raise ValueError(f"row {field} conflicts with registry")
            ids = {field: animal.animal_id for field in {key, "mouse_id", "animal_id"}
                   if field in fields and fields[field] != animal.animal_id}
            if ids:
                if isinstance(row, Mapping):
                    row = {**row, **ids}
                elif is_dataclass(row):
                    row = replace(row, **ids)
                else:
                    raise ValueError("aliases require mapping or dataclass rows")
            groups[animal.split].append(row)
        return {name: tuple(group) for name, group in groups.items()}

    def authorize(self, action: str, animal_ids: Iterable[str]) -> tuple[str, ...]:
        """Development access in the prospective D_TUS (U) prediction design."""
        if action not in _ACTIONS or self.evidence_label == "pending":
            raise ValueError("unsupported action or pending evidence")
        owners = []
        for name in animal_ids:
            animal = self.resolve(name)
            if animal.split != _ACTIONS[action]:
                raise ValueError(f"{action} forbidden for split {animal.split}")
            if animal.condition == "D_TUS":
                raise ValueError("D_TUS outcomes forbidden during prospective development")
            owners.append(animal.animal_id)
        if not owners:
            raise ValueError("empty development input")
        return tuple(owners)

    def register(self, samples: Iterable[Sample]) -> Registry:
        return Registry(self, tuple(samples))

    def balance(self) -> dict:
        return {split: _balance(a for a in self.animals if a.split == split)
                for split in sorted(SPLITS)}


def _balance(animals: Iterable[Animal]) -> dict:
    """All pairwise condition contrasts need one connected batch design.

    With additive fixed batch effects this bipartite connectivity criterion
    equals full rank of [condition, batch] with one reference level omitted.
    """
    animals = tuple(animals)
    counts = Counter(a.condition for a in animals)
    by_batch = defaultdict(Counter)
    litters = defaultdict(set)
    for animal in animals:
        by_batch[_key(animal.batch_id)][animal.condition] += 1
        litters[animal.condition].add(_key(animal.litter_id))
    connected = {"H_sham"}
    for _ in CONDITIONS:
        for cells in by_batch.values():
            if connected.intersection(cells):
                connected.update(cells)
    missing = sorted(CONDITIONS.difference(counts))
    status = ("missing_conditions" if missing else
              "batch_confounded" if connected != CONDITIONS else "connected")
    return {
        "status": status, "n_animals": len(animals),
        "n_litters": len({_key(a.litter_id) for a in animals}),
        "by_condition": {c: counts[c] for c in sorted(CONDITIONS)},
        "litters_by_condition": {c: len(litters[c]) for c in sorted(CONDITIONS)},
        "batch_by_condition": {b: {c: by_batch[b][c] for c in sorted(CONDITIONS)}
                               for b in sorted(by_batch)},
        "missing_conditions": missing,
        "batch_adjusted_identifiable": status == "connected",
    }


@dataclass(frozen=True)
class Registry:
    """Register all modalities together before any outcome processing."""

    cohort: Cohort
    samples: tuple[Sample, ...]

    def __post_init__(self):
        index, digests, units = {}, set(), set()
        held_payloads, prospective_payloads = set(), set()
        for sample in self.samples:
            if not isinstance(sample, Sample):
                raise ValueError("expected Sample")
            owner = self.cohort.resolve(sample.animal_id)
            key = _key(sample.sample_id)
            _key(sample.modality)
            digest = _digest(sample.source_sha256)
            original = digest if sample.original_sha256 is None else _digest(sample.original_sha256)
            if sample.identity_status not in IDENTITY or sample.preparation not in PREPARATIONS:
                raise ValueError("unknown identity or preparation")
            if sample.evidence_label != self.cohort.evidence_label:
                raise ValueError("sample evidence conflicts with registry")
            if sample.preparation == "synthetic" and sample.evidence_label != "synthetic":
                raise ValueError("synthetic preparation cannot be relabelled")
            if sample.evidence_label in {"animal", "public-neighbor"}:
                if sample.preparation == "phantom":
                    raise ValueError("phantom preparation cannot represent a biological recording")
                if sample.unit_id is None:
                    raise ValueError("a registered independent unit is required for biological samples")
            if sample.component is not None:
                if (sample.modality not in {"synaptic_current", "synaptic_events", "synaptic_summary"}
                        or sample.component not in {"EPSC", "IPSC"}):
                    raise ValueError("unexpected sample component")
            elif (sample.modality == "synaptic_summary"
                  or (sample.evidence_label in {"animal", "public-neighbor"}
                      and sample.modality in {"synaptic_current", "synaptic_events"})):
                raise ValueError("synaptic recordings require an explicit EPSC or IPSC component")
            unit_id = sample.sample_id if sample.unit_id is None else sample.unit_id
            unit = (owner.animal_id, _key(sample.modality), _key(unit_id), sample.component)
            conflicts = []
            if unit in units:
                conflicts.append("duplicate independent unit; summarize technical repeats first")
            if key in index:
                conflicts.append("duplicate sample ID")
            if {digest, original} & digests:
                conflicts.append("duplicate source payload or shared original")
            if conflicts:
                raise ValueError(", ".join(conflicts))
            units.add(unit)
            index[key] = replace(sample, animal_id=owner.animal_id, source_sha256=digest, unit_id=unit_id,
                                 original_sha256=original)
            digests.update((digest, original))
            if owner.split in HOLDOUTS:
                held_payloads.update((digest, original))
            elif owner.condition == "D_TUS":
                prospective_payloads.update((digest, original))
        object.__setattr__(self, "samples", tuple(index.values()))
        object.__setattr__(self, "_index", MappingProxyType(index))
        object.__setattr__(self, "_held_payloads", frozenset(held_payloads))
        object.__setattr__(self, "_prospective_payloads", frozenset(prospective_payloads))

    def check_development_sources(self, *digests: str) -> None:
        """Check declared identities only. Derived or unregistered copies need external review."""
        declared = {_digest(value) for value in digests}
        if declared & self._held_payloads:
            raise ValueError("holdout payload reused in a development or algorithm role")
        if declared & self._prospective_payloads:
            raise ValueError("D_TUS payload forbidden during prospective development")

    @property
    def sha256(self) -> str:
        return _sha({"cohort": asdict(self.cohort), "samples": [asdict(s) for s in self.samples]})

    def resolve(self, sample_id: str) -> Sample:
        try:
            return self._index[_key(sample_id)]
        except KeyError as exc:
            raise ValueError("unregistered sample ID") from exc

    def authorize(self, action: str, sample_ids: Iterable[str]) -> tuple[Sample, ...]:
        samples = tuple(self.resolve(s) for s in sample_ids)
        self.cohort.authorize(action, (s.animal_id for s in samples))
        if len(set(samples)) != len(samples):
            raise ValueError("duplicate development sample")
        if any(s.identity_status != "confirmed" or s.preparation == "pending" for s in samples):
            raise ValueError("unconfirmed identity or pending preparation")
        if len({(s.modality, s.preparation) for s in samples}) > 1:
            raise ValueError("separate modalities and preparations for development")
        return samples


@dataclass(frozen=True)
class Endpoint:
    name: str
    modality: str
    preparation: str
    unit: str


@dataclass(frozen=True)
class DevelopmentUse:
    action: str
    sample_ids: tuple[str, ...]


@dataclass(frozen=True)
class Prediction:
    animal_id: str
    endpoint: str
    value: float


@dataclass(frozen=True)
class Outcome:
    """One result per independent sample and endpoint in its declared unit."""

    sample_id: str
    endpoint: str
    value: float | None = None
    status: str = "measured"


def _holdout(registry: Registry, split: str) -> tuple[Animal, ...]:
    if split not in HOLDOUTS:
        raise ValueError("only held_out and final_confirmatory can be frozen")
    animals = tuple(a for a in registry.cohort.animals if a.split == split)
    if not animals or registry.cohort.evidence_label == "pending":
        raise ValueError("waiting for a registered holdout and evidence")
    return animals


def _required(registry, custody):
    if custody is not None and type(custody) is not Custody:
        raise ValueError("invalid custody service")
    if registry.cohort.evidence_label in {"animal", "public-neighbor"} and custody is None:
        raise ValueError("measured evidence needs a separate custodian")
    splits = sorted({a.split for a in registry.cohort.animals if a.split in HOLDOUTS})
    if "final_confirmatory" in splits and "held_out" not in splits:
        raise ValueError("final_confirmatory requires a registered held_out cohort")
    return splits


def _value(endpoint, value):
    x = _number(value)
    if endpoint.unit in {"Hz", "ms", "s", "count", "fraction"} and x < 0:
        raise ValueError("invalid negative endpoint")
    if endpoint.unit == "count" and not x.is_integer():
        raise ValueError("counts must be integers")
    if endpoint.unit == "fraction" and x > 1:
        raise ValueError("invalid fraction")
    if _key(endpoint.name) in {"isi_cv", "cv2"} and (x < 0 or (endpoint.name.casefold()=="cv2" and x > 2)):
        raise ValueError("invalid interval dispersion")
    return x


@contextmanager
def _ledger_guard(ledger: Path, registry_sha256: str, *, initialize: bool):
    """Serialize split commits and pin one registry across both split files."""
    lock = ledger / ".cohort-lock"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise ValueError("ledger busy or interrupted, review custody records") from exc
    try:
        pin = ledger / "registry.json"
        token = {"registry_sha256": registry_sha256}
        if initialize and not pin.exists():
            if any(ledger.glob("*.json")):
                raise ValueError("missing registry pin in a nonempty ledger")
            _write_once(pin, token)
        if not pin.exists() or pin.read_bytes() != _encode(token):
            raise ValueError("ledger registry mismatch across splits")
        yield
    finally:
        lock.rmdir()


def _development_lineage(registry, uses):
    lineage, used, preparations = [], set(), {}
    for use in uses:
        sources = registry.authorize(use.action, use.sample_ids)
        for source in sources:
            key = (use.action, source.sample_id)
            if key in used:
                raise ValueError("duplicate development sample for action")
            channel = (use.action, _key(source.modality))
            if preparations.setdefault(channel, source.preparation) != source.preparation:
                raise ValueError("mixed preparations across development uses")
            used.add(key)
        lineage.append({"action": use.action, "sample_ids": [s.sample_id for s in sources]})
    return lineage


def freeze_holdout(registry: Registry, *, ledger: Path, split: str,
                   endpoints: Iterable[Endpoint], predictions: Iterable[Prediction],
                   uses: Iterable[DevelopmentUse], model_sha256: str,
                   preprocessing_sha256: str, custody: Custody | None = None,
                   input_receipt_sha256: str | None = None, measurement_policy=None,
                   sealed_files=None, required_endpoints=None, handoff=None) -> str:
    """Freeze all endpoints and all predictions together, without outcomes.

    Keep the returned digest outside the custodian's ledger. Each split has one
    fixed file name, independent of model version, endpoint or roster digest.
    """
    animals = _holdout(registry, split)
    required = _required(registry, custody)
    registry.check_development_sources(model_sha256, preprocessing_sha256)
    targets, names, predicted = {}, set(), {}
    for endpoint in endpoints:
        name = _key(endpoint.name)
        _key(endpoint.modality)
        _key(endpoint.unit)
        if name in names or endpoint.preparation not in PREPARATIONS - {"pending"}:
            raise ValueError("duplicate endpoint or invalid preparation")
        names.add(name)
        targets[endpoint.name] = asdict(endpoint)
        predicted[endpoint.name] = {}
    if not targets:
        raise ValueError("at least one endpoint is required")
    from .measurements import SpikePolicy, SealedSpikeFiles, observation_ids
    from .file_access import stage_sources
    if measurement_policy is not None and type(measurement_policy) is not SpikePolicy:
        raise ValueError("unknown measurement policy")
    if registry.cohort.evidence_label in {"animal","public-neighbor"} and measurement_policy is None:
        raise ValueError("measured holdout requires a frozen measurement policy")
    measurement = measurement_policy.payload(targets) if measurement_policy is not None else None
    pins = origin = None
    if measurement_policy is not None:
        measurement_policy.validate_roster(registry)
        if input_receipt_sha256 is None:
            if type(sealed_files) is not SealedSpikeFiles:
                raise ValueError("register sealed file locations when freezing a measurement policy")
            ids = observation_ids(registry, measurement_policy)
            if set(sealed_files.files) != ids:
                raise ValueError("staged files must cover every declared sample exactly once")
            entries, origin = stage_sources(registry,handoff,outcome_files=sealed_files.files)
            pins = {k:entries["observation",k] for k in ids}
    if (sealed_files is not None or handoff is not None) and pins is None:
        raise ValueError("unexpected staged files or conflict with protected input plan")
    lineage = _development_lineage(registry, uses)
    if measurement_policy is not None:
        measurement_policy.validate_development(registry, lineage)
        measurement_policy.development_algorithm_matches(registry, lineage, model_sha256, preprocessing_sha256)
    for pred in predictions:
        owner = registry.cohort.require(pred.animal_id, split=split)
        if pred.endpoint not in targets or owner in predicted[pred.endpoint]:
            raise ValueError("duplicate prediction or unknown endpoint")
        predicted[pred.endpoint][owner] = _value(Endpoint(**targets[pred.endpoint]), pred.value)
    if any(set(rows) != {a.animal_id for a in animals} for rows in predicted.values()):
        raise ValueError("incomplete prediction roster")
    payload = {
        "schema": "animal-freeze/6", "registry_sha256": registry.sha256,
        "disclosure_policy":disclosure_policy(targets,required_endpoints),
        "input_receipt_sha256": None if input_receipt_sha256 is None else _digest(input_receipt_sha256),
        "evidence_label": registry.cohort.evidence_label, "split": split,
        "model_sha256": _digest(model_sha256), "uses": lineage,
        "preprocessing_sha256": _digest(preprocessing_sha256),
        "endpoints": targets, "predictions": predicted, "measurement":measurement,
        "estimator": "median_of_eligible_samples_then_equal_mouse_mae",
    }
    ledger = Path(ledger)
    ledger.mkdir(parents=True, exist_ok=True)
    with _ledger_guard(ledger, registry.sha256, initialize=True):
        from .conditional import verify_binding
        binding, _ = verify_binding(ledger, custody, payload, registry=registry)
        payload.update(binding if binding is not None else dict(
            outcome_pins=pins,source_handoff=origin,input_verification={}))
        return persist(ledger, split, payload, required, custody)


def _score_endpoint(registry: Registry, animals: tuple[Animal, ...],
                    endpoint: Endpoint, predictions: dict, observed: dict) -> dict:
    samples = defaultdict(list)
    for sample in registry.samples:
        if sample.modality == endpoint.modality and sample.preparation == endpoint.preparation:
            samples[sample.animal_id].append(sample)
    rows, estimable = [], []
    for animal in animals:
        units = samples[animal.animal_id]
        reasons, values = Counter(), []
        unit_status, combinations = [], Counter()
        if not units:
            reasons["no_registered_sample"] += 1
        for sample in units:
            result = observed.get((sample.sample_id, endpoint.name))
            status = result.status if result is not None else "no_outcome"
            excluded = []
            if sample.identity_status != "confirmed":
                excluded.append("identity_" + sample.identity_status)
            if status != "measured":
                excluded.append(status)
            unit_status.append(dict(sample_id=sample.sample_id,unit_id=sample.unit_id,
                                    identity_status=sample.identity_status,outcome_status=status,
                                    eligible=not excluded))
            if excluded:
                reasons[excluded[0]] += 1
                combinations["+".join(excluded)] += 1
            else:
                values.append(float(result.value))
        measured = _number(median(values)) if values else None
        prediction = predictions[animal.animal_id]
        if values:
            estimable.append(animal)
        rows.append({
            "animal_id": animal.animal_id, "condition": animal.condition,
            "n_registered_samples": len(units), "n_eligible": len(values),
            "unit_status":unit_status, "exclusion_combinations":dict(combinations),
            "missing_reasons": dict(reasons), "observed": measured,
            "prediction": prediction,
            "absolute_error": _number(abs(measured - prediction)) if values else None,
        })

    def summarize(group):
        errors = [r["absolute_error"] for r in group if r["absolute_error"] is not None]
        return {
            "n_registered": len(group), "n_estimable": len(errors),
            "n_missing": len(group) - len(errors),
            "mae": math.fsum(e / len(errors) for e in errors) if errors else None,
        }

    return {
        **asdict(endpoint), **summarize(rows), "animals": rows,
        "by_condition": {c: summarize([r for r in rows if r["condition"] == c])
                         for c in sorted(CONDITIONS)},
        "estimable_balance": _balance(estimable),
    }


def unblind_holdout(registry: Registry, *, ledger: Path, split: str,
                    freeze_sha256: str, outcomes: Iterable[Outcome], custody: Custody | None = None) -> dict:
    """Consume a single split before iterating the outcomes, even on failure.

    The custodian should supply a lazy iterable that only opens outcomes when
    iterated. No independent treatment-effect or causal estimate is returned.
    """
    animals = _holdout(registry, split)
    required = _required(registry, custody)
    ledger = Path(ledger)
    freeze_sha256 = _digest(freeze_sha256)
    content = (ledger / f"{split}.freeze.json").read_bytes()
    if hashlib.sha256(content).hexdigest() != _digest(freeze_sha256):
        raise ValueError("freeze digest mismatch")
    frozen = json.loads(content)
    if (frozen.get("schema") != "animal-freeze/6" or frozen["split"] != split
            or frozen["registry_sha256"] != registry.sha256):
        raise ValueError("frozen registry or split mismatch")
    registry.check_development_sources(frozen["model_sha256"], frozen["preprocessing_sha256"])
    endpoints = {name: Endpoint(**fields) for name, fields in frozen["endpoints"].items()}
    from .measurements import SpikePolicy, SealedSpikeFiles, _read_reserved_spikes
    policy=None
    declared_ephys = None
    algorithm_matches = None
    if frozen["measurement"] is not None:
        if type(outcomes) is not SealedSpikeFiles:
            raise ValueError("frozen spike policy requires sealed files")
        policy=SpikePolicy(**frozen["measurement"]["settings"])
        policy.validate_roster(registry)
        declared_ephys = policy.validate_development(registry, frozen["uses"])
        algorithm_matches = policy.development_algorithm_matches(
            registry, frozen["uses"], frozen["model_sha256"], frozen["preprocessing_sha256"])
        if policy.payload(frozen["endpoints"])!=frozen["measurement"]:
            raise ValueError("altered measurement policy")
    elif registry.cohort.evidence_label in {"animal","public-neighbor"}:
        raise ValueError("cannot submit unrestricted measured outcomes")
    receipt = {"freeze_sha256": freeze_sha256, "split": split, "registry_sha256": registry.sha256,
               "evidence_label": registry.cohort.evidence_label, "animal_confirmatory": False,
               "declared_origin": registry.cohort.evidence_label, "verified_origin": None,
               "biological_validation": False}
    with _ledger_guard(ledger, registry.sha256, initialize=False):
        from .conditional import verify_binding
        binding, bound_matches = verify_binding(ledger, custody, frozen, registry=registry)
        if binding is not None and any(v != frozen.get(k) for k,v in binding.items()):
            raise ValueError("staged outcomes differ from the approved input plan")
        receipt.update(
            prediction_type=("conditional_on_joint_anonymous_inputs"
                             if frozen["input_receipt_sha256"] else "no_conditional_inputs_declared"),
            feature_roster=("joint_across_registered_splits" if binding is not None else None),
            row_independence_verified=False, derived_input_lineage_verified=False,
            registered_holdout_overlap_checked=True,
            declared_ephys_development_samples=declared_ephys,
            algorithm_overlap_with_declared_samples=bound_matches if binding is not None else algorithm_matches,
            preparation_check=("no_measurement_policy_unchecked" if policy is None else
                               "matched_declared_ephys_only" if declared_ephys else "no_development_ephys_declared"),
            training_acquisition_verified=False,
            input_receipt_sha256=frozen["input_receipt_sha256"],
            source_handoff=frozen["source_handoff"],
            input_verification=frozen["input_verification"],
            acoustic_prediction_verified=False, algorithm_execution_verified=False,
        )
        if binding is not None and "scalar_control" in binding:
            receipt.update(prediction_type="synthetic_arithmetic_control",
                           feature_roster="one_private_passive_median_per_identity",
                           scalar_control=binding["scalar_control"])
        reserve(ledger, split, required, custody, freeze_sha256, receipt)
    try:
        if policy is not None:
            outcomes = _read_reserved_spikes(registry,split,outcomes,policy,endpoints,frozen["outcome_pins"])
        observed = {}
        for outcome in outcomes:
            sample = registry.resolve(outcome.sample_id)
            registry.cohort.require(sample.animal_id, split=split)
            endpoint = endpoints.get(outcome.endpoint)
            if (endpoint is None or endpoint.modality != sample.modality
                    or endpoint.preparation != sample.preparation):
                raise ValueError("wrong endpoint, modality or preparation")
            key = (sample.sample_id, outcome.endpoint)
            if key in observed:
                raise ValueError("duplicate sample outcome")
            if outcome.status == "measured":
                _value(endpoint, outcome.value)
            elif outcome.status not in MISSING or outcome.value is not None:
                raise ValueError("missing outcomes need a reason and no value")
            observed[key] = outcome
        scores = {name: _score_endpoint(registry, animals, endpoint,
                                        frozen["predictions"][name], observed)
                  for name, endpoint in endpoints.items()}
        result = {**receipt, "registered_balance": _balance(animals), "endpoints": scores,
                  "measurement":frozen["measurement"],
                  "progression":progression(frozen["disclosure_policy"],scores),
                  "scored_values_sha256":_sha([asdict(o) for o in observed.values()])}
        finish(ledger,custody,receipt,result)
        return result
    except Exception as exc:
        failure = {**receipt, "error": type(exc).__name__}
        _write_once(ledger / f"{split}.failed.json", failure)
        if custody:
            _write_once(custody.location / f"{split}.failed.json", failure)
        raise
