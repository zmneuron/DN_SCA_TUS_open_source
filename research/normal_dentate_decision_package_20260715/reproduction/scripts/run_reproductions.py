from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import subprocess
import time
from pathlib import Path

import matplotlib.pyplot as plt
import nest
import numpy as np
import yaml


ROOT = Path(__file__).resolve().parents[4]
PACKAGE = Path(__file__).resolve().parents[2]


def load_project_models() -> dict[str, dict]:
    config = yaml.safe_load((ROOT / "models/mainline/normal.yaml").read_text(encoding="utf-8"))
    frozen = json.loads((ROOT / "models/mainline/frozen_parameters.json").read_text(encoding="utf-8"))["params"]
    cell_models = config["simulations"]["nest_basal_activity"]["cell_models"]
    dn_e_constants = dict(cell_models["dn_excitatory_glutamatergic"]["constants"])
    dn_i_constants = dict(cell_models["dn_inhibitory_gabaergic"]["constants"])
    dn_e_constants["I_e"] = frozen["I_e__dn_excitatory_glutamatergic"]
    dn_i_constants["I_e"] = frozen["I_e__dn_inhibitory_gabaergic"]
    return {
        "project_dn_e_ca": {
            "model": cell_models["dn_excitatory_glutamatergic"]["model"],
            "constants": dn_e_constants,
            "source": "models/mainline/normal.yaml + models/mainline/frozen_parameters.json",
        },
        "project_dn_i_ca": {
            "model": cell_models["dn_inhibitory_gabaergic"]["model"],
            "constants": dn_i_constants,
            "source": "models/mainline/normal.yaml + models/mainline/frozen_parameters.json",
        },
    }


def load_dbbs_models(repo: Path) -> dict[str, dict]:
    path = repo / "configurations/mouse/in-vitro/nest/cell_models/eglif_cond_alpha_multisyn.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    cell_models = config["cell_models"]
    return {
        "dbbs_dcn_p": {
            "model": cell_models["dcn_p"]["model"],
            "constants": cell_models["dcn_p"]["constants"],
            "source": str(path),
        },
        "dbbs_dcn_i": {
            "model": cell_models["dcn_i"]["model"],
            "constants": cell_models["dcn_i"]["constants"],
            "source": str(path),
        },
    }


def write_network_comparison(repo: Path, output_path: Path) -> None:
    dbbs = yaml.safe_load((repo / "configurations/mouse/cell_types/dcn.yaml").read_text(encoding="utf-8"))
    project = yaml.safe_load((ROOT / "models/mainline/normal.yaml").read_text(encoding="utf-8"))
    rows = [
        {"feature": "DN projection-cell density", "dbbs_reference": dbbs["cell_types"]["dcn_p"]["spatial"]["density"], "current_project": project["cell_types"]["dn_excitatory_glutamatergic"]["spatial"]["density"], "interpretation": "Current project density is higher; compare species/region and effective partition volume."},
        {"feature": "DN inhibitory-cell density", "dbbs_reference": dbbs["cell_types"]["dcn_i"]["spatial"]["density"], "current_project": project["cell_types"]["dn_inhibitory_gabaergic"]["spatial"]["density"], "interpretation": "Current project density is higher and uses a non-dentate morphology proxy."},
        {"feature": "PC to projection-cell rule", "dbbs_reference": f"AllToAll affinity={dbbs['connectivity']['purkinje_to_dcn_p']['affinity']}", "current_project": f"FixedIndegree={project['connectivity']['purkinje_to_dn_excitatory_glutamatergic']['indegree']}", "interpretation": "Rule semantics differ and cannot be compared only by a scalar weight."},
        {"feature": "PC to inhibitory-cell rule", "dbbs_reference": f"AllToAll affinity={dbbs['connectivity']['purkinje_to_dcn_i']['affinity']}", "current_project": f"FixedIndegree={project['connectivity']['purkinje_to_dn_inhibitory_gabaergic']['indegree']}", "interpretation": "Convergence distributions require explicit audit."},
        {"feature": "MF to projection-cell rule", "dbbs_reference": f"AllToAll affinity={dbbs['connectivity']['mossy_fibers_to_dcn_p']['affinity']}", "current_project": f"FixedIndegree={project['connectivity']['mossy_fibers_to_dn_excitatory_glutamatergic']['indegree']}", "interpretation": "Input statistics and spatial correlation are unresolved."},
        {"feature": "MF to inhibitory-cell pathway", "dbbs_reference": "not present in dcn.yaml core", "current_project": f"FixedIndegree={project['connectivity']['mossy_fibers_to_dn_inhibitory_gabaergic']['indegree']}", "interpretation": "Current pathway needs a direct primary-evidence audit."},
    ]
    write_csv(output_path, rows)


def install_module() -> None:
    module_path = Path(os.environ["DNSCA_CEREBMODULE_PATH"]).expanduser().resolve()
    if "eglif_cond_alpha_multisyn" not in nest.node_models:
        nest.Install(str(module_path))


def normalize_constants(model_name: str, constants: dict) -> dict:
    defaults = nest.GetDefaults(model_name)
    return {key: value for key, value in constants.items() if key in defaults}


def firing_rate(model_name: str, constants: dict, current_delta: float) -> float:
    nest.ResetKernel()
    install_module()
    nest.resolution = 0.1
    params = normalize_constants(model_name, constants)
    params["I_e"] = float(params.get("I_e", 0.0)) + current_delta
    cell = nest.Create(model_name, params=params)
    recorder = nest.Create("spike_recorder")
    nest.Connect(cell, recorder)
    nest.Simulate(3000.0)
    times = np.asarray(recorder.events["times"], dtype=float)
    return float(np.count_nonzero(times >= 500.0) / 2.5)


def pause_protocol(model_name: str, constants: dict, amplitude: float = -150.0) -> dict:
    nest.ResetKernel()
    install_module()
    nest.resolution = 0.1
    params = normalize_constants(model_name, constants)
    cell = nest.Create(model_name, params=params)
    recorder = nest.Create("spike_recorder")
    generator = nest.Create(
        "dc_generator",
        params={"amplitude": amplitude, "start": 1000.0, "stop": 1300.0},
    )
    nest.Connect(generator, cell)
    nest.Connect(cell, recorder)
    nest.Simulate(2200.0)
    times = np.asarray(recorder.events["times"], dtype=float)
    windows = {
        "baseline_rate_hz": (500.0, 1000.0),
        "pause_rate_hz": (1000.0, 1300.0),
        "early_recovery_rate_hz": (1300.0, 1500.0),
        "late_recovery_rate_hz": (1700.0, 2200.0),
    }
    result = {"spike_times_ms": times.tolist(), "inhibitory_current_pA": amplitude}
    for key, (start, stop) in windows.items():
        result[key] = float(np.count_nonzero((times >= start) & (times < stop)) / ((stop - start) / 1000.0))
    baseline = result["baseline_rate_hz"]
    result["rebound_ratio"] = result["early_recovery_rate_hz"] / baseline if baseline > 0 else None
    return result


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def plot_results(if_rows: list[dict], pause_rows: list[dict], output_dir: Path) -> None:
    palette = {
        "dbbs_dcn_p": "#4C78A8",
        "dbbs_dcn_i": "#72B7B2",
        "project_dn_e_ca": "#F2B134",
        "project_dn_i_ca": "#59A14F",
    }
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.1), constrained_layout=True)
    for model_id in palette:
        rows = [row for row in if_rows if row["model_id"] == model_id]
        axes[0].plot(
            [row["current_delta_pA"] for row in rows],
            [row["rate_hz"] for row in rows],
            marker="o",
            label=model_id,
            color=palette[model_id],
        )
    axes[0].axvline(0, color="#B9BDC6", lw=0.8)
    axes[0].set(xlabel="Current relative to configured I_e (pA)", ylabel="Firing rate (Hz)", title="I–F protocol")
    axes[0].legend(frameon=False, fontsize=6)

    labels = [row["model_id"] for row in pause_rows]
    x = np.arange(len(labels))
    width = 0.25
    axes[1].bar(x - width, [row["baseline_rate_hz"] for row in pause_rows], width, label="baseline", color="#4C78A8")
    axes[1].bar(x, [row["pause_rate_hz"] for row in pause_rows], width, label="inhibition", color="#D65F5F")
    axes[1].bar(x + width, [row["early_recovery_rate_hz"] for row in pause_rows], width, label="early recovery", color="#59A14F")
    axes[1].set_xticks(x, labels, rotation=25, ha="right")
    axes[1].set(ylabel="Firing rate (Hz)", title="Pause/recovery protocol")
    axes[1].legend(frameon=False, fontsize=6)
    fig.suptitle("Normal dentate single-cell protocol comparison", fontweight="bold")
    for suffix, dpi in (("png", 220), ("pdf", 300), ("svg", 300)):
        fig.savefig(output_dir / f"normal_dentate_single_cell_protocols.{suffix}", dpi=dpi)
    plt.close(fig)


def git_commit(repo: Path) -> str:
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cerebellar-models-repo", type=Path, required=True)
    parser.add_argument("--cereb-nest-repo", type=Path, required=True)
    parser.add_argument("--modeldb-repo", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=PACKAGE)
    args = parser.parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    results_dir = output_dir / "results"
    figures_dir = output_dir / "figures"
    logs_dir = output_dir / "logs"
    for path in (results_dir, figures_dir, logs_dir):
        path.mkdir(parents=True, exist_ok=True)

    started = time.time()
    install_module()
    models = load_dbbs_models(args.cerebellar_models_repo) | load_project_models()
    currents = [-100.0, -50.0, -25.0, 0.0, 25.0, 50.0, 100.0, 150.0]
    if_rows = []
    pause_rows = []
    parameter_rows = []
    for model_id, spec in models.items():
        for key, value in sorted(spec["constants"].items()):
            parameter_rows.append({"model_id": model_id, "parameter": key, "value": value, "source": spec["source"]})
        for current in currents:
            if_rows.append(
                {
                    "model_id": model_id,
                    "current_delta_pA": current,
                    "rate_hz": firing_rate(spec["model"], spec["constants"], current),
                }
            )
        pause = pause_protocol(spec["model"], spec["constants"])
        pause_rows.append({"model_id": model_id, **{key: value for key, value in pause.items() if key != "spike_times_ms"}})
        (results_dir / f"{model_id}_pause_spikes.json").write_text(
            json.dumps(pause, indent=2) + "\n", encoding="utf-8"
        )

    write_csv(results_dir / "if_protocol.csv", if_rows)
    write_csv(results_dir / "pause_recovery_protocol.csv", pause_rows)
    write_csv(results_dir / "cell_parameter_comparison.csv", parameter_rows)
    write_network_comparison(args.cerebellar_models_repo, results_dir / "network_configuration_comparison.csv")
    plot_results(if_rows, pause_rows, figures_dir)

    old_test = subprocess.run(
        ["python", str(args.cereb_nest_repo / "Tests/Check_Models.py")],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONPATH": os.environ.get("PYTHONPATH", "")},
    )
    (logs_dir / "cereb_nest_original_test.log").write_text(
        old_test.stdout + "\n--- stderr ---\n" + old_test.stderr, encoding="utf-8"
    )

    genesis = subprocess.run(["bash", "-lc", "command -v genesis || true"], capture_output=True, text=True, check=False).stdout.strip()
    modeldb_status = {
        "repository": "ModelDBRepository/136175",
        "commit": git_commit(args.modeldb_repo),
        "runtime_required": "GENESIS",
        "runtime_found": bool(genesis),
        "status": "completed" if genesis else "blocked",
        "reason": "GENESIS runtime is not installed; source and published protocols were audited but exact execution was not possible." if not genesis else "GENESIS runtime found.",
        "protocols_found": ["current injection", "voltage clamp", "synaptic input", "rebound heterogeneity"],
    }
    (results_dir / "modeldb_136175_reproduction_status.json").write_text(
        json.dumps(modeldb_status, indent=2) + "\n", encoding="utf-8"
    )

    metadata = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "nest": nest.__version__,
        "random_seed": "deterministic single-cell protocols; no random generators",
        "duration_seconds": round(time.time() - started, 3),
        "repositories": {
            "dbbs-lab/cerebellar-models": git_commit(args.cerebellar_models_repo),
            "dbbs-lab/cereb-nest": git_commit(args.cereb_nest_repo),
            "ModelDBRepository/136175": git_commit(args.modeldb_repo),
        },
        "cereb_nest_original_test_exit_code": old_test.returncode,
        "modeldb_exact_execution": modeldb_status["status"],
    }
    (output_dir / "reproduction_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metadata, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
