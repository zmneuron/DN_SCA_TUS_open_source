"""Explicit model capabilities and candidate parent/configuration checks."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from ..analysis.recording import embedded_simulation
from ..assets import sha256_file
from ..paths import package_root


THREE_DN = {"dn_excitatory_glutamatergic", "dn_inhibitory_local", "dn_inhibitory_nucleo_olivary"}


def validate_candidate_contract(entry, scaffold: Path) -> dict:
    root = package_root()
    configuration = yaml.safe_load((root / entry.configuration).read_text())
    simulation = configuration["simulations"]["nest_basal_activity"]
    actual, counts = embedded_simulation(scaffold)
    has_three = THREE_DN.issubset(simulation["cell_models"])
    if has_three != ("three_class_dn" in entry.capabilities):
        raise ValueError("Explicit three_class_dn capability disagrees with configured cell identities")
    parents = entry.raw.get("parent_hashes", {})
    for relative, expected in parents.items():
        path = root / relative
        if not path.is_file() or sha256_file(path) != expected:
            raise ValueError(f"Candidate parent hash mismatch: {relative}")
    # Candidate entries declare which YAML they compiled. Existing mainline
    # assets retain their historical provenance without silently rewriting it.
    if entry.raw.get("candidate_contract_version"):
        if not parents:
            raise ValueError("Candidate must declare parent_hashes")
    if has_three or entry.raw.get("candidate_contract_version"):
        if set(actual.get("cell_models", {})) != set(simulation["cell_models"]):
            raise ValueError("Embedded scaffold cell identities disagree with candidate configuration")
        for group in ("cell_models", "connection_models"):
            for name, expected in simulation.get(group, {}).items():
                observed = actual.get(group, {}).get(name, {})
                for key in ("model", "constants", "synapses", "weight", "delay", "receptor_type"):
                    if key in expected and expected[key] != observed.get(key):
                        raise ValueError(f"Stale embedded candidate configuration: {group}.{name}.{key}")
        for name, expected in entry.raw.get("population_counts", {}).items():
            if counts.get(name) != expected:
                raise ValueError(f"Candidate population count mismatch: {name}")
    return {"capabilities": list(entry.capabilities), "parent_hashes": parents,
            "population_counts": counts, "configuration_sha256": sha256_file(root / entry.configuration)}
