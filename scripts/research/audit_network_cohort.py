"""Deterministic synthetic counterexamples for the full-network animal registry.

Run from the repository root with PYTHONPATH=.:src. No animal inputs are read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from dataclasses import replace

from dn_sca_tus.full_network.cohort import (
    Animal, Cohort, DevelopmentUse, Endpoint, Outcome, Prediction, Sample,
    freeze_holdout, unblind_holdout,
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "research/full_network_rebuild_20261219/cohort"
SOURCE = ROOT / "src/dn_sca_tus/full_network"


def sha(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def legacy_probe() -> dict:
    """Probe only the public behavior of the checked-out low-level APIs."""
    from dn_sca_tus.final_model.data import CellObservation, MouseRecord, summarize_dataset
    from dn_sca_tus.final_model.validation import evaluate_holdout
    from dn_sca_tus.full_network.behavior import summarize_behavior
    from dn_sca_tus.full_network.body import BodyTrace, BodyTraceRecord, split_body_trace
    from dn_sca_tus.full_network.synaptic import (
        SynapticEvent, SynapticEventTable, split_synaptic_events,
    )

    mouse = "SYN-01"
    syn = SynapticEvent(mouse, "SYN-C", 1., 10., 1., 4., "EPSC", evidence_label="synthetic")
    table = SynapticEventTable((syn, syn), "synthetic", "synthetic", "synthetic")
    trace = BodyTrace((BodyTraceRecord(mouse, 0., "LF", 0., 1., 1),), "synthetic", "synthetic")
    events = split_synaptic_events(table, {mouse: "train"})
    body = split_body_trace(trace, {mouse: "held_out"})
    behavior = summarize_behavior([
        {"animal_id": mouse, "time_s": 1., "event": "refused"},
        {"animal_id": "SYN-02", "time_s": 2., "event": "complete"},
    ])
    cell = CellObservation(mouse, "SYN-C", "D-US", "confirmed", "active", 1., "synthetic")
    summaries = summarize_dataset((
        MouseRecord(mouse, "held_out", (cell,), "synthetic"),
        MouseRecord("SYN-ALIAS-01", "train", (), "synthetic"),
        MouseRecord("SYN-02", "held_out", (), "synthetic"),
    ))
    score = evaluate_holdout(summaries, {mouse: 0.})
    paths = [SOURCE / name for name in ("body.py", "synaptic.py", "behavior.py")]
    paths.extend(SOURCE.parent / "final_model" / name for name in ("data.py", "validation.py"))
    return {
        "evidence_label": "synthetic", "animal_confirmatory": False, "real_animals": 0,
        "source_sha256": {str(p.relative_to(ROOT)): file_hash(p) for p in paths},
        "independent_maps_accept_same_animal_in_distinct_splits":
            set(events) == {"train"} and set(body) == {"held_out"},
        "duplicate_event_retained": len(events["train"].events) == 2,
        "mixed_behavior_combines_refusal_and_completion":
            behavior.refused and behavior.beam_time_s is not None,
        "alias_across_splits_accepted_without_crosswalk": len(summaries) == 3,
        "legacy_registered_in_holdout": sum(s.split == "held_out" for s in summaries),
        "legacy_reported_n_mice": score.n_mice,
        "legacy_reported_n_estimable": score.n_estimable,
    }
