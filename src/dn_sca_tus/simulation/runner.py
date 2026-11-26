from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import h5py

from ..assets import require_assets_valid
from ..benchmark.schema import validate_normal_v2_parameter_file
from ..config import RunSpec
from ..manifest import finalize_provenance, initialize_run_directory
from ..paths import legacy_root, package_root
from ..registry import get_model
from ..stimulation.dn_tus_protocol import DNStimulationProtocol, load_dn_stimulation_protocol
from ..stimulation.mechanistic import MechanisticProtocol, load_mechanistic_protocol
from .contracts import validate_candidate_contract
from .identity import execution_identity, prior_execution


def _uses_normal_v2_contract(entry) -> bool:
    return "three_class_dn" in entry.capabilities


def _run_id(model_id: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{model_id.replace('.', '-')}"


def _materialize_run_scaffold(source: Path, run_dir: Path) -> Path:
    destination = run_dir / "data" / "input_scaffold.hdf5"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    portable_component = legacy_root() / "cerebellar_models" / "nest_models" / "build_models.py"
    try:
        with h5py.File(destination, "r+") as handle:
            for dataset in handle["files"].values():
                metadata = json.loads(str(dataset.attrs.get("meta", "{}")))
                if metadata.get("active_config") is not True:
                    continue
                payload = json.loads(dataset[()].decode("utf-8"))
                changed = False
                for component in payload.get("components", []):
                    module = str(component.get("module", ""))
                    if module.endswith("cerebellar_models/nest_models/build_models.py"):
                        component["module"] = str(portable_component)
                        changed = True
                if changed:
                    encoded = json.dumps(payload, separators=(",", ":")).encode("utf-8")
                    if len(encoded) > dataset.dtype.itemsize:
                        raise ValueError("Portable scaffold configuration exceeds embedded HDF5 capacity")
                    dataset[()] = encoded
                break
    except OSError:
        pass
    return destination


def _enable_spike_only_recording(scaffold_path: Path) -> int:
    """Remove multimeters only from a copied run scaffold."""
    removed = 0
    with h5py.File(scaffold_path, "r+") as handle:
        for dataset in handle["files"].values():
            metadata = json.loads(str(dataset.attrs.get("meta", "{}")))
            if metadata.get("active_config") is not True:
                continue
            payload = json.loads(dataset[()].decode("utf-8"))
            devices = payload["simulations"]["nest_basal_activity"]["devices"]
            for name in list(devices):
                if devices[name].get("device") == "multimeter":
                    del devices[name]
                    removed += 1
            encoded = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            if len(encoded) > dataset.dtype.itemsize:
                raise ValueError("Spike-only configuration exceeds embedded HDF5 capacity")
            dataset[()] = encoded
            break
        else:
            raise ValueError("Copied scaffold has no active embedded configuration")
    return removed


def _protocol_asset_path(
    protocol: DNStimulationProtocol | MechanisticProtocol,
    value: str | None,
) -> Path | None:
    if value is None:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = protocol.path.parent / path
    return path.resolve()


def _dn_stimulation_config(
    spec: RunSpec,
    *,
    allow_hypothesis_only: bool = False,
    allow_mechanistic_hypothesis: bool = False,
) -> tuple[dict, list[Path]]:
    if spec.stimulation_config is None:
        if spec.stimulation:
            raise ValueError(
                "Arbitrary runtime stimulation overrides are disabled; use --stimulation-config"
            )
        return {}, []
    if spec.stimulation:
        raise ValueError("stimulation and stimulation_config cannot be combined")
    protocol_payload = json.loads(Path(spec.stimulation_config).read_text(encoding="utf-8"))
    if int(protocol_payload.get("schema_version", 0)) in {2, 3}:
        protocol = load_mechanistic_protocol(
            spec.stimulation_config,
            verify_assets=True,
            evidence_mode="hypothesis-only" if allow_mechanistic_hypothesis else "formal",
        )
        if not protocol.formal_network_allowed and not allow_mechanistic_hypothesis:
            protocol.require_formal_network_ready()
        references = [
            protocol.acoustic_field_asset,
            *protocol.mechanism_components.values(),
            *protocol.channel_assets.values(),
            *protocol.sensory_drive_assets.values(),
        ]
        if not protocol.formal_network_allowed and any(
            reference.evidence_level != "hypothesis_only" for reference in references
        ):
            raise ValueError(
                "Mechanistic hypothesis runs require every referenced asset to be hypothesis_only"
            )
        field_path = _protocol_asset_path(protocol, protocol.acoustic_field_asset.path)
        mechanism_paths = {
            name: _protocol_asset_path(protocol, reference.path)
            for name, reference in protocol.mechanism_components.items()
        }
        channel_paths = {
            name: _protocol_asset_path(protocol, reference.path)
            for name, reference in protocol.channel_assets.items()
        }
        sensory_paths = {
            name: _protocol_asset_path(protocol, reference.path)
            for name, reference in protocol.sensory_drive_assets.items()
        }
        inputs = [protocol.path]
        inputs.extend(
            path
            for path in [field_path, *sensory_paths.values(), *mechanism_paths.values(), *channel_paths.values()]
            if path
        )
        stimulation = {
            "tus_enabled": True,
            "sim_duration": max(window[1] for window in protocol.windows_ms.values()),
            "tus_model": "dn_mechanistic_conductance",
            "tus_surrogate_mode": protocol.execution_mode,
            "dn_tus_protocol_path": str(protocol.path),
            "mechanistic_protocol_path": str(protocol.path),
            "dn_tus_protocol_schema_version": 2,
            "dn_tus_protocol_id": protocol.protocol_id,
            "dn_tus_evidence_mode": (
                "formal" if protocol.formal_network_allowed else "hypothesis_only"
            ),
            "dn_tus_expected_direction": protocol.expected_direction,
            "dn_tus_suppression_mechanism": protocol.suppression_mechanism,
            "dn_tus_windows_ms": {
                name: list(window) for name, window in protocol.windows_ms.items()
            },
            "acoustic_field": {
                "mode": "external_hdf5",
                "path": str(field_path),
                "sha256": protocol.acoustic_field_asset.sha256,
            },
            "dn_mechanistic_channel_paths": {
                name: str(path) for name, path in channel_paths.items() if path
            },
            "dn_mechanistic_channel_hashes": {
                name: protocol.channel_assets[name].sha256 for name in channel_paths
            },
            "dn_mechanistic_mechanism_paths": {
                name: str(path) for name, path in mechanism_paths.items() if path
            },
            "dn_mechanistic_mechanism_hashes": {
                name: protocol.mechanism_components[name].sha256 for name in mechanism_paths
            },
            "dn_mechanistic_sensory_paths": {
                name: str(path) for name, path in sensory_paths.items()
            },
            "dn_mechanistic_sensory_hashes": {
                name: protocol.sensory_drive_assets[name].sha256 for name in sensory_paths
            },
            "dn_mechanistic_ablation_contract": list(protocol.ablation_contract),
            "dn_mechanistic_recovery_contract": dict(protocol.recovery_contract),
            "mechanistic_network_ablation_overrides": {
                **({"w__dn_inhibitory_nucleo_olivary_to_io": 0.0} if "no_io_off" in protocol.active_ablations else {}),
                **({"w__dn_inhibitory_local_to_excitatory": 0.0} if "dn_i_local_to_dn_e_off" in protocol.active_ablations else {}),
            },
            **{
                name: float(getattr(protocol.stimulation, name))
                for name in (
                    "carrier_freq_hz",
                    "prf_hz",
                    "duty_cycle",
                    "pulse_width_ms",
                    "train_duration_ms",
                    "inter_train_interval_ms",
                    "phase_rad",
                )
            },
            "protocol_pressure_peak_kpa": float(protocol.stimulation.pressure_peak_kpa),
            "stim_start": float(protocol.windows_ms["during"][0]),
            "stim_stop": float(protocol.windows_ms["during"][1]),
        }
        return stimulation, inputs
    protocol = load_dn_stimulation_protocol(spec.stimulation_config, verify_assets=True)
    if not protocol.formal_network_allowed:
        if not allow_hypothesis_only or protocol.status != "blocked_hypothesis_only":
            protocol.require_formal_network_ready()
        references = [
            protocol.field_asset,
            *protocol.response_surfaces.values(),
            *protocol.adapters.values(),
        ]
        if any(reference.evidence_level != "hypothesis_only" for reference in references):
            raise ValueError(
                "Hypothesis DN-TUS runs require every field, response surface and adapter "
                "to be explicitly labelled hypothesis_only"
            )
    field_path = _protocol_asset_path(protocol, protocol.field_asset.path)
    surface_paths = {
        cell_type: _protocol_asset_path(protocol, reference.path)
        for cell_type, reference in protocol.response_surfaces.items()
    }
    adapter_paths = {
        cell_type: _protocol_asset_path(protocol, reference.path)
        for cell_type, reference in protocol.adapters.items()
    }
    inputs = [protocol.path]
    inputs.extend(path for path in [field_path, *surface_paths.values(), *adapter_paths.values()] if path)
    stimulation = {
        "tus_enabled": True,
        "sim_duration": max(window[1] for window in protocol.windows_ms.values()),
        "tus_model": "dn_response_surface",
        "tus_surrogate_mode": "dn_cell_type_lookup",
        "dn_tus_protocol_path": str(protocol.path),
        "acoustic_field": {
            "mode": "external_hdf5",
            "path": str(field_path),
            "sha256": protocol.field_asset.sha256,
        },
        "dn_response_surface_paths": {
            cell_type: str(path) for cell_type, path in surface_paths.items() if path
        },
        "dn_adapter_paths": {
            cell_type: str(path) for cell_type, path in adapter_paths.items() if path
        },
        "dn_tus_protocol_id": protocol.protocol_id,
        "dn_tus_evidence_mode": (
            "formal" if protocol.formal_network_allowed else "hypothesis_only"
        ),
        "dn_tus_expected_direction": protocol.expected_direction,
        "dn_tus_baseline_state_id": protocol.baseline_state_id,
        "dn_tus_windows_ms": {
            name: list(window) for name, window in protocol.windows_ms.items()
        },
        **{
            name: float(getattr(protocol.stimulation, name))
            for name in (
                "carrier_freq_hz",
                "prf_hz",
                "duty_cycle",
                "pulse_width_ms",
                "train_duration_ms",
                "inter_train_interval_ms",
                "phase_rad",
            )
        },
        "protocol_pressure_peak_kpa": float(protocol.stimulation.pressure_peak_kpa),
        "stim_start": float(protocol.windows_ms["during"][0]),
        "stim_stop": float(protocol.windows_ms["during"][1]),
    }
    return stimulation, inputs


def _legacy_config(entry, spec: RunSpec, run_dir: Path) -> tuple[dict, list[Path]]:
    root = package_root()
    raw = entry.raw
    scaffold = root / raw["scaffold"]
    candidate_contract = validate_candidate_contract(entry, scaffold)
    run_scaffold = _materialize_run_scaffold(scaffold, run_dir)
    spike_only_recording = bool(
        raw.get("dn_tus_mechanistic_allowed", False)
        and (spec.n_runs > 1 or raw.get("dn_tus_spike_only_default", False))
    )
    removed_multimeters = (
        _enable_spike_only_recording(run_scaffold) if spike_only_recording else 0
    )
    params = root / raw["parameters"]
    if _uses_normal_v2_contract(entry):
        validate_normal_v2_parameter_file(params, root / raw["configuration"])
    output_name = str(raw.get("output_filename", f"{entry.model_id.replace('.', '_')}.h5"))
    canonical_readback_targets = {
        "I_e__dn_excitatory_glutamatergic": {"tolerance": 1e-6},
        "I_e__dn_inhibitory_gabaergic": {"tolerance": 1e-6},
        "I_e__purkinje_cell": {"tolerance": 1e-6},
        "I_e__io": {"tolerance": 1e-6},
        "w__purkinje_to_dn_excitatory_glutamatergic": {"tolerance": 1e-6},
        "w__purkinje_to_dn_inhibitory_gabaergic": {"tolerance": 1e-6},
        "w__dn_gabaergic_to_excitatory": {"tolerance": 1e-6},
        "w__dn_rim_excitatory_to_excitatory": {"tolerance": 1e-6},
        "w__io_to_dn_excitatory_glutamatergic": {"tolerance": 1e-6},
        "w__io_to_dn_inhibitory_gabaergic": {"tolerance": 1e-6},
        "rate__background_noise_full": {"tolerance": 1e-6},
        "rate__io_poisson_input_full": {"tolerance": 1e-6},
    }
    if _uses_normal_v2_contract(entry):
        parameter_payload = json.loads(params.read_text(encoding="utf-8"))
        canonical_readback_targets = {
            key: {"tolerance": 1e-6}
            for key in parameter_payload.get("params", {})
            if key.startswith(("I_e__", "w__"))
        }
    config = {
        "model_contract": candidate_contract,
        "search_pattern": str(run_scaffold),
        "selected_hdf5": str(run_scaffold),
        "tus_enabled": bool(raw.get("tus_enabled", False)),
        "params_json_path": str(params),
        "output_dir_tus": str(run_dir / "data"),
        "output_filename_tus": output_name,
        "output_dir_basal": str(run_dir / "data"),
        "output_filename_basal": output_name,
        "n_runs": spec.n_runs,
        "seed_base": spec.seed_base,
        "dry_run": spec.dry_run,
        "module_name": entry.model_id,
        "condition_scope": str(raw.get("condition_mode", "normal")),
        "sim_param_overrides": dict(raw.get("sim_param_overrides", {})),
        "base_pathology_overrides": dict(raw.get("base_pathology_overrides", {})),
        "base_pathology_label": str(raw.get("base_pathology_label", "")),
        "readback_validate_overrides": True,
        "readback_validation_targets": canonical_readback_targets,
        "readback_validation_require_clean": bool(raw.get("readback_validation_require_clean", True)),
        "recording_mode": "spike_only" if spike_only_recording else "full",
        "removed_multimeter_count": removed_multimeters,
    }
    config.update(dict(raw.get("tus", {})))
    for path_key in ("pc_sonic_lookup_path", "pc_sonic_lookup_manifest_path"):
        if path_key in config and not Path(str(config[path_key])).is_absolute():
            config[path_key] = str((root / str(config[path_key])).resolve())
    stimulation_config, stimulation_inputs = _dn_stimulation_config(
        spec,
        allow_hypothesis_only=bool(raw.get("dn_tus_hypothesis_allowed", False)),
        allow_mechanistic_hypothesis=bool(raw.get("dn_tus_mechanistic_allowed", False)),
    )
    if stimulation_config and not bool(raw.get("dn_tus_protocols_enabled", False)):
        raise ValueError(
            f"Model {entry.model_id} does not permit DN-TUS stimulation protocols"
        )
    config.update(stimulation_config)
    constraint_inputs = [
        root / path for path in raw.get("open_data_constraint_assets", [])
    ]
    if constraint_inputs:
        config["open_data_constraint_assets"] = [str(path) for path in constraint_inputs]
    return config, [scaffold, root / entry.configuration, params, *stimulation_inputs, *constraint_inputs]


def run_model(spec: RunSpec) -> dict:
    require_assets_valid()
    entry = get_model(spec.model_id)
    if entry.entrypoint.startswith("extension:"):
        extension_id = entry.entrypoint.split(":", 1)[1]
        from ..extensions.dn_direct import run_extension

        output_dir = initialize_run_directory(spec, _run_id(spec.model_id))
        payload = run_extension(
            extension_id,
            output_dir=output_dir,
            seed=spec.seed_base,
            n_runs=spec.n_runs,
        )
        input_paths = []
        if entry.configuration:
            input_paths.append(package_root() / entry.configuration)
        input_paths.extend(package_root() / path for path in entry.assets)
        provenance = finalize_provenance(
            output_dir,
            model_id=entry.model_id,
            status="completed",
            inputs=input_paths,
        )
        return {
            "run_dir": str(output_dir),
            "status": "completed",
            "results": payload,
            "provenance": provenance,
        }
    if not entry.entrypoint.startswith("legacy:"):
        raise ValueError(f"Model {entry.model_id} is not a simulation entrypoint")
    run_dir = initialize_run_directory(spec, _run_id(spec.model_id))
    config, inputs = _legacy_config(entry, spec, run_dir)
    config_path = run_dir / "worker_config.json"
    result_path = run_dir / "worker_result.json"
    config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    bundled_module = Path(
        os.environ.get(
            "DNSCA_CEREBMODULE_PATH",
            str(package_root() / "assets" / "nest_module" / "cerebmodule.so"),
        )
    ).expanduser().resolve()
    identity = execution_identity(config, inputs, bundled_module)
    previous = prior_execution([spec.output_dir.resolve(), package_root() / "runs", package_root() / "results"], identity, run_dir)
    if previous is not None:
        identity.update({"status": "reused", "reused_from": previous["run_dir"]})
        (run_dir / "execution_identity.json").write_text(json.dumps(identity, indent=2) + "\n")
        return previous
    identity_path = run_dir / "execution_identity.json"
    identity_path.write_text(json.dumps(identity, indent=2) + "\n")
    environment = os.environ.copy()
    environment.update(
        {
            "DN_SCA_MODE": str(entry.raw.get("condition_mode", "normal")),
            "DNSCA_LEGACY_MANIFEST": str(run_dir / "logs" / "legacy_manifest.jsonl"),
            "DNSCA_CEREBMODULE_PATH": str(bundled_module),
            "DNSCA_PACKAGE_ROOT": str(package_root()),
            "HDF5_USE_FILE_LOCKING": "FALSE",
        }
    )
    runtime_library_dirs = [
        Path(sys.prefix) / "lib64" / "nest",
        Path(sys.prefix) / "lib64",
        Path(sys.prefix) / "lib",
    ]
    existing_library_path = environment.get("LD_LIBRARY_PATH")
    if existing_library_path:
        runtime_library_dirs.append(Path(existing_library_path))
    environment["LD_LIBRARY_PATH"] = os.pathsep.join(
        str(path) for path in runtime_library_dirs if str(path)
    )
    python_path = [str(package_root() / "src"), str(legacy_root())]
    if environment.get("PYTHONPATH"):
        python_path.append(environment["PYTHONPATH"])
    environment["PYTHONPATH"] = os.pathsep.join(python_path)
    log_path = run_dir / "logs" / "simulation.log"
    command = [
        sys.executable,
        "-m",
        "dn_sca_tus.simulation.legacy_worker",
        "--config",
        str(config_path),
        "--result",
        str(result_path),
        "--resolved-config",
        str(run_dir / "resolved_legacy_config.json"),
    ]
    started = time.monotonic()
    try:
        with log_path.open("w", encoding="utf-8") as log:
            completed = subprocess.run(
                command,
                cwd=legacy_root(),
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            )
    except OSError as exc:
        identity.update({"status": "failed", "failure_reason": str(exc),
                         "elapsed_seconds": time.monotonic() - started, "exit_code": None})
        identity_path.write_text(json.dumps(identity, indent=2) + "\n")
        raise
    identity.update({"elapsed_seconds": time.monotonic() - started, "exit_code": completed.returncode,
                     "status": "worker_finished" if completed.returncode == 0 else "failed"})
    identity_path.write_text(json.dumps(identity, indent=2) + "\n")
    if completed.returncode != 0 or not result_path.is_file():
        identity.update({"status": "failed", "failure_reason": "worker_exit_or_missing_result"})
        identity_path.write_text(json.dumps(identity, indent=2) + "\n")
        tail = "\n".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-40:])
        raise RuntimeError(f"Legacy simulation worker failed with exit code {completed.returncode}:\n{tail}")
    worker_payload = json.loads(result_path.read_text(encoding="utf-8"))
    if not worker_payload.get("ok"):
        identity.update({"status": "failed", "failure_reason": worker_payload.get("error", "worker_reported_failure")})
        identity_path.write_text(json.dumps(identity, indent=2) + "\n")
        raise RuntimeError(str(worker_payload.get("error", "Legacy simulation worker failed")))
    results = worker_payload["results"]
    status = "dry-run" if spec.dry_run else "completed"
    effective = []
    for path in sorted((run_dir / "data").rglob("*.h5")):
        with h5py.File(path, "r") as handle:
            meta = handle.get("metadata")
            if meta is not None and "mechanistic_runtime_json" in meta.attrs:
                runtime = json.loads(meta.attrs["mechanistic_runtime_json"])
                effective.append({"file": str(path.relative_to(run_dir)),
                                  "parameters": runtime.get("effective_neuron_parameters", {}),
                                  "exposure_record": runtime.get("exposure_record", {})})
    if effective:
        (run_dir / "effective_neuron_parameters.json").write_text(json.dumps(effective, indent=2) + "\n")
    identity["status"] = status
    identity_path.write_text(json.dumps(identity, indent=2) + "\n")
    try:
        provenance = finalize_provenance(run_dir, model_id=entry.model_id, status=status, inputs=inputs)
    except Exception as exc:
        identity.update({"status": "failed", "failure_reason": f"provenance_finalization: {exc}"})
        identity_path.write_text(json.dumps(identity, indent=2) + "\n")
        raise
    return {"run_dir": str(run_dir), "status": status, "results": results, "provenance": provenance}
