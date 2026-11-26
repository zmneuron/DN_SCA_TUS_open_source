from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml


def validate_normal_v2_parameter_file(parameter_path: Path, configuration_path: Path) -> dict:
    payload = json.loads(parameter_path.read_text(encoding="utf-8"))
    configuration = yaml.safe_load(configuration_path.read_text(encoding="utf-8"))
    if int(payload.get("schema_version", 0)) < 2:
        raise ValueError("normal-v2 parameter schema_version must be >=2")
    params = payload.get("params")
    bounds = payload.get("parameter_bounds")
    sources = payload.get("sources")
    protocols = payload.get("fit_protocols")
    if not isinstance(params, dict) or not params:
        raise ValueError("normal-v2 params must be a non-empty mapping")
    observed_hash = hashlib.sha256(
        json.dumps(params, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    if payload.get("params_sha256") != observed_hash:
        raise ValueError("normal-v2 params_sha256 does not match the canonical parameter mapping")
    if not isinstance(bounds, dict) or not isinstance(sources, list) or not sources or not isinstance(protocols, list) or not protocols:
        raise ValueError("normal-v2 parameters require bounds, sources and fit protocols")
    simulation = configuration["simulations"]["nest_basal_activity"]
    cells = set(simulation["cell_models"])
    connections = set(simulation["connection_models"])
    allowed_rates = {"background_noise_full", "dn_e_poisson_excitation_full", "io_poisson_input_full"}
    for key, value in params.items():
        if key.startswith("I_e__"):
            valid = key[5:] in cells
        elif key.startswith("cell__"):
            try:
                _, cell_type, parameter = key.split("__", 2)
            except ValueError:
                valid = False
            else:
                valid = cell_type in cells and parameter in configuration["simulations"]["nest_basal_activity"]["cell_models"][cell_type]["constants"]
        elif key.startswith("w__"):
            valid = key[3:] in connections
        elif key.startswith("rate__"):
            valid = key[6:] in allowed_rates
        else:
            valid = False
        if not valid:
            raise ValueError(f"Unknown normal-v2 parameter: {key}")
        if not isinstance(value, (int, float)):
            raise TypeError(f"normal-v2 parameter must be numeric: {key}")
        if key in bounds:
            lower, upper = map(float, bounds[key])
            if not lower <= float(value) <= upper:
                raise ValueError(f"normal-v2 parameter outside declared bounds: {key}={value}")
    return {"schema_version": payload["schema_version"], "parameter_count": len(params), "source_count": len(sources)}
