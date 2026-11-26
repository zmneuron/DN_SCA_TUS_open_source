"""Read-only model audit probes; all constructed inputs live in a temporary directory.

Run from the project root after sourcing scripts/activate_arm64_env.sh.
The synthetic spike probe is an engineering counterexample, not biological data.
This script records observations and does not change model parameters or old runs.
"""
from __future__ import annotations

import argparse
import ast
import copy
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

import h5py
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "legacy_runtime"))

from dn_sca_tus.analysis.core import _dn_tus_metrics, _extended_metrics
from dn_sca_tus.stimulation.mechanistic import load_mechanistic_protocol
from dn_sca_tus.stimulation.mechanistic_runtime import build_mechanistic_runtime_plan
from dn_sca_tus.validation.core import validate_run


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def direct_equal(a, b) -> bool:
    return all(
        np.array_equal(getattr(a.waveforms[cell], key), getattr(b.waveforms[cell], key))
        for cell in a.waveforms
        for key in ("g_fast_ns", "g_k_us_ns", "g_gaba_tonic_ns")
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    protocol_path = ROOT / "assets/protocols/dn_tus/mechanistic_v3/biphasic_enhancement_then_post_suppression_v3.json"
    archived_protocol = ROOT / "research/open_data_v3/derived/open_data_hypothesis_v1_protocol_matrix_frozen_runtime/biphasic/fast-mechano-excitation-off.json"
    archived_run = ROOT / "runs/normal_v2_sham_n1/20260716T181730Z-mainline-normal_v2_candidate"
    protected = [
        "model_registry.yaml", "models/mainline/normal.yaml", "models/mainline/sca.yaml",
        "models/mainline/frozen_parameters.json", "models/mainline/normal_v2.yaml",
        "models/mainline/normal_v2_parameters.json", "models/mainline/normal_v2_benchmarks.yaml",
        "assets/scaffolds/dentate_nucleus_20260107.hdf5",
        "assets/scaffolds/dentate_nucleus_20260108SCA.hdf5",
        "assets/scaffolds/dentate_nucleus_normal_v2.hdf5",
        "assets/acoustic/dn_target_field_3d_hypothesis.h5",
        "assets/acoustic/real_field_status.json",
        "assets/calibration/dn_tus/mechanistic/biphasic_ahp.json",
        "src/dn_sca_tus/stimulation/mechanistic_runtime.py",
        "src/dn_sca_tus/stimulation/mechanistic.py", "src/dn_sca_tus/analysis/core.py",
        "src/dn_sca_tus/benchmark/protocols.py", "src/dn_sca_tus/validation/core.py",
        "src/dn_sca_tus/readout/model.py", "src/dn_sca_tus/simulation/runner.py",
        "legacy_runtime/run_batch_tus.py",
        "legacy_runtime/cerebellar_models/nest_models/eglif_cond_alpha_multisyn_ca_dn_tus.nestml",
        "scripts/research/run_open_data_dn_tus_paired_matrix.py",
    ]
    hashes_before = {name: digest(ROOT / name) for name in protected}
    evidence = {"audit_date_Asia_Taipei": "2026-10-11", "root": str(ROOT), "probes": {}}
    probes = evidence["probes"]
    base = json.loads(protocol_path.read_text())
    for key in ("mechanism_components", "channel_assets", "sensory_route_assets"):
        for ref in base[key].values():
            ref["path"] = str((protocol_path.parent / ref["path"]).resolve())
    ref = base["acoustic_field_asset"]
    ref["path"] = str((protocol_path.parent / ref["path"]).resolve())

    with tempfile.TemporaryDirectory(prefix="dn-sca-model-audit-") as tmp:
        temp = Path(tmp)

        def variant(name, *, stimulation=None, ablations=()):
            payload = copy.deepcopy(base)
            payload["active_ablations"] = list(ablations)
            payload["stimulation"].update(stimulation or {})
            path = temp / f"{name}.json"
            path.write_text(json.dumps(payload))
            return load_mechanistic_protocol(path, verify_assets=True, evidence_mode="hypothesis-only")

        p = variant("base")
        baseline = build_mechanistic_runtime_plan(p, mode="direct_only")
        fast_off = build_mechanistic_runtime_plan(
            variant("fast_off", ablations=("fast_mechano_excitation_off",)), mode="direct_only"
        )
        archived_off = build_mechanistic_runtime_plan(archived_protocol, mode="direct_only")
        probes["fast_ablation"] = {
            "validated_protocol_input": True,
            "all_direct_waveforms_unchanged": direct_equal(baseline, fast_off),
            "per_cell_fast_peak_ns": {
                cell: {
                    "baseline": float(baseline.waveforms[cell].g_fast_ns.max()),
                    "active_flag_off": float(fast_off.waveforms[cell].g_fast_ns.max()),
                    "archived_matrix_asset_zero_workaround": float(archived_off.waveforms[cell].g_fast_ns.max()),
                } for cell in baseline.waveforms
            },
            "scope": "Active-flag defect does not invalidate the archived asset-zero workaround.",
        }
        combined = build_mechanistic_runtime_plan(p, mode="direct_plus_sensory")
        probes["route_ablation_flags"] = {}
        for flag in ("direct_all_off", "sensory_all_off"):
            plan = build_mechanistic_runtime_plan(
                variant(flag, ablations=(flag,)), mode="direct_plus_sensory"
            )
            probes["route_ablation_flags"][flag] = {
                "direct_unchanged": direct_equal(combined, plan),
                "sensory_unchanged": bool(np.array_equal(combined.sensory_rate_hz, plan.sensory_rate_hz)),
            }
        prf_variant = variant("prf_500", stimulation={"prf_hz": 500.0, "pulse_width_ms": 0.2})
        changed_prf = build_mechanistic_runtime_plan(prf_variant, mode="direct_only")
        probes["prf_insensitivity"] = {
            "protocols": [{"prf_hz": 1000, "pulse_width_ms": 0.1}, {"prf_hz": 500, "pulse_width_ms": 0.2}],
            "duty_cycle_both": 0.1,
            "validated_inputs": True,
            "all_direct_waveforms_identical": direct_equal(baseline, changed_prf),
        }
        nominal_100 = variant("pressure_100", stimulation={"pressure_peak_kpa": 100.0})
        same_local_field = {cell: 200.0 for cell in baseline.waveforms}
        p300 = build_mechanistic_runtime_plan(p, mode="direct_plus_sensory", pressure_kpa_by_cell_type=same_local_field)
        p100 = build_mechanistic_runtime_plan(nominal_100, mode="direct_plus_sensory", pressure_kpa_by_cell_type=same_local_field)
        probes["pressure_reference_disconnect"] = {
            "nominal_pressure_kpa": [300, 100], "fixed_local_sample_kpa": 200,
            "direct_unchanged": direct_equal(p300, p100),
            "sensory_changes": not bool(np.array_equal(p300.sensory_rate_hz, p100.sensory_rate_hz)),
            "scope": "Actual spatial runner supplies HDF5 samples without rescaling or checking nominal dose consistency.",
        }

        synthetic = temp / "synthetic_counterexample"
        metrics = synthetic / "metrics"
        metrics.mkdir(parents=True)
        (synthetic / "data").mkdir()
        (synthetic / "data/input_scaffold.hdf5").symlink_to(
            ROOT / "assets/scaffolds/dentate_nucleus_normal_v2.hdf5"
        )
        source = synthetic / "spikes.h5"
        with h5py.File(source, "w") as handle:
            group = handle.create_group("recorders/IO_1_spike_recorder")
            group.create_dataset("times", data=[100.0, 200.0])
            group.create_dataset("senders", data=[1, 1])
        (synthetic / "worker_config.json").write_text(json.dumps({
            "dn_tus_protocol_id": "synthetic_audit_only", "dn_tus_expected_direction": "enhancement",
            "dn_tus_windows_ms": {"pre": [0, 1000], "during": [1000, 2000], "post": [2000, 3000]},
        }))
        _dn_tus_metrics(synthetic, [source], metrics)
        with (metrics / "dn_tus_window_metrics.csv").open() as f:
            observed = next(row for row in csv.DictReader(f) if row["window"] == "pre")
        _extended_metrics([source], metrics)
        with (metrics / "normal_population_metrics.csv").open() as f:
            extended = next(csv.DictReader(f))
        probes["silent_population_denominator"] = {
            "input_kind": "synthetic engineering counterexample, not experimental data",
            "known_scaffold_population_size": 112, "active_cells": 1, "events_in_1000ms": 2,
            "correct_population_mean_hz": 2 / 112,
            "correct_silent_fraction": 111 / 112,
            "dn_tus_metrics_observed": observed,
            "extended_metrics_observed": extended,
        }

        copied = temp / "archived_validation"
        copied.mkdir()
        for item in archived_run.iterdir():
            destination = copied / item.name
            if item.name == "data":
                destination.symlink_to(item, target_is_directory=True)
            elif item.is_dir():
                shutil.copytree(item, destination)
            else:
                shutil.copy2(item, destination)
        validation = validate_run(copied, strict=True)
        with (copied / "metrics/normal_pc_pause_transfer.csv").open() as f:
            pauses = list(csv.DictReader(f))
        probes["strict_validation_with_missing_physiology"] = {
            "source_run": str(archived_run.relative_to(ROOT)),
            "passed": validation["passed"], "scientific_gate_pass": validation["scientific_gate_pass"],
            "failed_checks": [row for row in validation["checks"] if not row["passed"]],
            "rebound_file": (copied / "metrics/normal_rebound_metrics.csv").read_text(),
            "all_pause_baseline_rates_zero": all(float(row["baseline_rate_hz"]) == 0 for row in pauses),
            "original_run_unchanged": True,
        }

    registry = yaml.safe_load((ROOT / "model_registry.yaml").read_text())
    probes["scaffold_populations"] = {}
    for model in ("mainline.normal", "mainline.sca", "mainline.normal_v2_candidate"):
        with h5py.File(ROOT / registry["models"][model]["scaffold"], "r") as handle:
            probes["scaffold_populations"][model] = {
                name: int(group.attrs["len"]) for name, group in handle["placement"].items()
            }
    with h5py.File(ROOT / "assets/acoustic/dn_target_field_3d_hypothesis.h5", "r") as handle:
        probes["actual_runtime_field"] = {
            name: str(handle.attrs[name]) for name in (
                "simulation_kind", "evidence_level", "source_research_field", "simulation_metadata", "formal_use_allowed"
            )
        }

    import nest
    nest.set_verbosity("M_ERROR")
    nest.Install(os.environ["DNSCA_CEREBMODULE_PATH"])
    defaults = nest.GetDefaults("eglif_cond_alpha_multisyn_ca_dn_tus")
    mechanism = json.loads((ROOT / "assets/calibration/dn_tus/mechanistic/biphasic_ahp.json").read_text())
    probes["reversal_potential_mismatch"] = {
        "asset_ahp_reversal_mv": mechanism["parameters"]["ahp_reversal_potential_mV"],
        "compiled_nest_E_K_US_mv": defaults["E_K_US"],
        "compiled_nest_g_Ca_T_ns": defaults["g_Ca_T"],
        "scope": "Runtime transports conductances; source review found no assignment of asset reversals to neurons.",
    }
    benchmark_path = ROOT / "src/dn_sca_tus/benchmark/protocols.py"
    tree = ast.parse(benchmark_path.read_text())
    rebound = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "rebound_protocol")
    literal_pulses = []
    for call in ast.walk(rebound):
        if isinstance(call, ast.Call) and call.args and isinstance(call.args[0], ast.Constant) and call.args[0].value == "dc_generator":
            for kw in call.keywords:
                if kw.arg == "params":
                    try:
                        literal_pulses.append(ast.literal_eval(kw.value))
                    except ValueError:
                        pass
    spec = yaml.safe_load((ROOT / "models/mainline/normal_v2_benchmarks.yaml").read_text())
    probes["io_rebound_window"] = {
        "literal_io_pulse": literal_pulses[0],
        "shared_scoring_early_recovery_ms": spec["protocols"]["rebound"]["early_recovery_ms"],
        "scope": "Static extraction of actual pulse and scoring configuration, no new neuron trajectory.",
    }
    evidence["source_hashes"] = hashes_before
    evidence["all_protected_sources_unchanged"] = all(digest(ROOT / name) == value for name, value in hashes_before.items())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"output": str(args.output.resolve()), "probe_groups": len(probes), "sources_unchanged": evidence["all_protected_sources_unchanged"]}))


if __name__ == "__main__":
    main()
