"""Custodian-only comparison of subtype metadata, a separate inventory and a spike policy.

An exact match to a retained declaration cannot establish the truth of its contents.
Do not send the documents or any of their identifying fields to a predictor.
"""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256

from .cohort import HOLDOUTS, Registry, _encode, _digest, _sha
from .disease import _read_declaration
from .file_access import SourceHandoff
from .measurements import SpikePolicy


def _inventory(encoded, registry, policy, *, draft):
    if type(registry) is not Registry or type(policy) is not SpikePolicy:
        raise ValueError("registry and measurement policy required")
    row, review, held = _read_declaration(encoded, registry, draft=draft)
    policy.validate_roster(registry)
    for key in ("preparation", "nucleus", "laterality", "cell_class"):
        if row[key] != getattr(policy, key):
            raise ValueError(f"missing or incompatible training and holdout {key}")
    if not review.training_samples or "measurement_for_each_subject" in review.missing:
        raise ValueError("training measurements required for every declared subject")
    expected = {a.animal_id for a in registry.cohort.animals
                if a.split in HOLDOUTS and a.condition == "D_sham"}
    if not expected or held != expected:
        raise ValueError("incomplete D_sham holdout roster for the declared study")
    sample_ids = sorted({registry.resolve(v["sample_id"]).sample_id for v in row["input_measurements"]})
    sources = []
    for key in sample_ids:
        sample = registry.resolve(key)
        owner = registry.cohort.resolve(sample.animal_id)
        sources.append(dict(asdict(sample), split=owner.split, condition=owner.condition))
    declaration = {k: v for k, v in row.items() if k != "source_sha256"}
    content = _encode(dict(schema="lcn-subtype-source-inventory/1", declaration=declaration,
                           training_sources=sources, policy_sha256=_sha(asdict(policy)),
                           holdout_splits={name:registry.cohort.split_for(name) for name in held}))
    return content, review, row["source_sha256"], held


def subtype_inventory_bytes(draft: bytes, *, registry: Registry, policy: SpikePolicy) -> bytes:
    """Acquisition side, before submission. Keep these bytes and the digest independently."""
    return _inventory(draft, registry, policy, draft=True)[0]


def check_subtype_pair(declaration: bytes, *, registry: Registry, policy: SpikePolicy,
                       handoff: SourceHandoff) -> dict:
    """Compare delivered declarations without reading a path, recording or spontaneous outcome."""
    if type(handoff) is not SourceHandoff or type(handoff.content) is not bytes:
        raise ValueError("separately retained subtype inventory required")
    digest = sha256(handoff.content).hexdigest()
    if _digest(handoff.expected_sha256) != digest:
        raise ValueError("retained source inventory digest mismatch")
    content, review, declared, held = _inventory(declaration, registry, policy, draft=False)
    if _digest(declared) != digest or handoff.content != content:
        raise ValueError("source inventory differs from the submitted declaration or registry")
    records = [s for s in registry.samples if s.animal_id in held and s.modality == "spontaneous"]
    result = review.receipt()
    result.update(scope="matched_metadata_and_spike_policy_only", source_inventory_matched=True,
                  source_inventory_sha256=digest, registry_sha256=registry.sha256,
                  spike_policy_matched=True, policy_sha256=_sha(asdict(policy)),
                  registered_holdout_records=len(records), holdout_animals_estimable=None,
                  holdout_records_without_confirmed_identity=sum(s.identity_status != "confirmed" for s in records),
                  model_fit_verified=False, selection_eligible=False)
    return result
