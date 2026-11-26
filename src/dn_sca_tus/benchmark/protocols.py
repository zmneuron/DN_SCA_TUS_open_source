from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import numpy as np
import yaml

from ..paths import package_root
from .metrics import pause_transfer_metrics, spike_train_metrics


DN_TYPES = (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_nucleo_olivary",
    "dn_inhibitory_local",
)
INTRINSIC_TYPES = DN_TYPES + ("io",)


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        rows = [{"status": "not_run"}]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _assets() -> tuple[dict, dict, dict]:
    root = package_root()
    config = yaml.safe_load((root / "models/mainline/normal_v2.yaml").read_text(encoding="utf-8"))
    params = json.loads((root / "models/mainline/normal_v2_parameters.json").read_text(encoding="utf-8"))
    spec = yaml.safe_load((root / "models/mainline/normal_v2_benchmarks.yaml").read_text(encoding="utf-8"))
    return config, params, spec


def _install_model_module(nest) -> None:
    model_path = Path(os.environ["DNSCA_CEREBMODULE_PATH"]).expanduser().resolve()
    try:
        nest.GetDefaults("eglif_cond_alpha_multisyn_ca")
    except Exception:
        nest.Install(str(model_path))


def _normalized_constants(nest, model: str, constants: dict) -> dict:
    defaults = nest.GetDefaults(model)
    return {key: value for key, value in constants.items() if key in defaults}


def _single_cell(cell_type: str, current_delta: float, duration_ms: float, transient_ms: float, overrides: dict | None = None) -> dict:
    import nest

    config, params, _ = _assets()
    cell_model = config["simulations"]["nest_basal_activity"]["cell_models"][cell_type]
    nest.ResetKernel()
    _install_model_module(nest)
    nest.resolution = 0.1
    constants = _normalized_constants(nest, cell_model["model"], dict(cell_model["constants"]))
    base_current = float((overrides or {}).get("I_e", params["params"][f"I_e__{cell_type}"]))
    constants["I_e"] = base_current + float(current_delta)
    for key, value in (overrides or {}).items():
        if key == "I_e":
            continue
        constants[key] = value
    cell = nest.Create(cell_model["model"], params=constants)
    recorder = nest.Create("spike_recorder")
    nest.Connect(cell, recorder)
    nest.Simulate(duration_ms)
    times = np.asarray(recorder.events["times"], dtype=float)
    return {"cell_type": cell_type, "current_delta_pA": current_delta, **spike_train_metrics(times, start_ms=transient_ms, stop_ms=duration_ms)}


def validate_rebound_windows(protocol: dict) -> None:
    previous_stop = 0.0
    for key in ("baseline_ms", "inhibition_ms", "early_recovery_ms", "late_recovery_ms"):
        start, stop = map(float, protocol[key])
        if not np.isfinite([start, stop]).all() or start < previous_stop or stop <= start:
            raise ValueError(f"Invalid or overlapping rebound window: {key}")
        previous_stop = stop


def _matched_pc_train(rng, synchrony: float, jitter_ms: float, pause_ms: float, duration_ms: float = 1000.0) -> np.ndarray:
    n_pc, rate_hz = 100, 50.0
    pause_start = 500.0
    event_count = int(n_pc * rate_hz * duration_ms / 1000.0)
    asynchronous = rng.uniform(0.0, duration_ms, event_count)
    synchronous_count = int(event_count * synchrony)
    anchors = np.arange(20.0, duration_ms, 20.0)
    synchronous = rng.choice(anchors, synchronous_count, replace=True) + rng.normal(0.0, jitter_ms, synchronous_count)
    times = np.concatenate([asynchronous[synchronous_count:], synchronous])
    in_pause = (times >= pause_start) & (times < pause_start + pause_ms)
    times[in_pause] = rng.uniform(0.0, pause_start, np.count_nonzero(in_pause))
    return np.sort(times[(times >= 0.0) & (times < duration_ms)])


def pc_timing_fixture_protocol(output_dir: Path, seed: int = 26050800) -> dict:
    _, _, spec = _assets()
    protocol = spec["protocols"]["pc_timing"]
    rows = []
    for synchrony in protocol["synchrony_fraction"]:
        for jitter in protocol["jitter_ms"]:
            for pause_ms in protocol["pause_duration_ms"]:
                rng = np.random.default_rng(seed + len(rows))
                pc_times = _matched_pc_train(rng, synchrony, jitter, pause_ms)
                dn_times = pc_times[::max(1, int(15 - 20 * synchrony))] + 4.0
                metrics = pause_transfer_metrics(dn_times, pause_start_ms=500.0, pause_stop_ms=500.0 + pause_ms)
                locking = float(np.mean(np.abs((dn_times - 4.0) % 20.0) <= max(1.0, jitter))) if dn_times.size else 0.0
                rows.append({
                    "synchrony_fraction": synchrony,
                    "jitter_ms": jitter,
                    "pause_duration_ms": pause_ms,
                    "input_event_count": int(pc_times.size),
                    "response_origin": "synthetic_fixture",
                    "spike_time_locking": locking,
                    **metrics,
                })
    path = output_dir / "normal_pc_pause_transfer.csv"
    _write_csv(path, rows)
    return {"protocol": "pc-timing", "output": str(path), "rows": len(rows), "status": "synthetic_fixture_only", "boundary": "Synthetic DN times are an analysis fixture and cannot validate physiology."}


def _tsodyks_responses(intervals_ms, *, u: float, tau_rec_ms: float, tau_fac_ms: float = 0.0) -> list[float]:
    resource, utilization = 1.0, u
    responses = []
    for interval in intervals_ms:
        resource = 1.0 - (1.0 - resource) * np.exp(-interval / tau_rec_ms)
        if tau_fac_ms > 0:
            utilization = u + utilization * (1.0 - u) * np.exp(-interval / tau_fac_ms)
        else:
            utilization = u
        response = utilization * resource
        responses.append(float(response))
        resource -= response
    return responses


def synapse_formula_fixture_protocol(output_dir: Path) -> dict:
    _, _, spec = _assets()
    protocol = spec["protocols"]["synapse"]
    rows = []
    candidates = {"single_fast": (0.5, 50.0), "parallel_slow": (0.15, 1200.0)}
    for model, (u, tau_rec) in candidates.items():
        for interval in protocol["paired_pulse_interval_ms"]:
            responses = _tsodyks_responses([10000.0, interval], u=u, tau_rec_ms=tau_rec)
            rows.append({"model": model, "protocol": "paired_pulse", "frequency_hz": "", "interval_ms": interval, "pulse": 2, "normalized_response": responses[-1] / responses[0]})
        for frequency in protocol["train_frequency_hz"]:
            interval = 1000.0 / float(frequency)
            for pulse_count in protocol["train_pulse_count"]:
                responses = _tsodyks_responses([10000.0] + [interval] * (pulse_count - 1), u=u, tau_rec_ms=tau_rec)
                rows.append({"model": model, "protocol": "train", "frequency_hz": frequency, "interval_ms": interval, "pulse": pulse_count, "normalized_response": responses[-1] / responses[0]})
        long_count = int(protocol["long_train_ms"] / 20.0)
        responses = _tsodyks_responses([10000.0] + [20.0] * (long_count - 1) + [protocol["recovery_ms"]], u=u, tau_rec_ms=tau_rec)
        rows.append({"model": model, "protocol": "long_recovery", "frequency_hz": 50.0, "interval_ms": protocol["recovery_ms"], "pulse": long_count + 1, "normalized_response": responses[-1] / responses[0]})
    for frequency in protocol["train_frequency_hz"]:
        interval = 1000.0 / float(frequency)
        fast = _tsodyks_responses([10000.0] + [interval] * 49, u=0.5, tau_rec_ms=50.0)
        slow = _tsodyks_responses([10000.0] + [interval] * 49, u=0.15, tau_rec_ms=1200.0)
        combined = 0.65 * np.asarray(fast) + 0.35 * np.asarray(slow)
        rows.append({"model": "parallel_combined", "protocol": "train", "frequency_hz": frequency, "interval_ms": interval, "pulse": 50, "normalized_response": float(combined[-1] / combined[0])})
    path = output_dir / "normal_synaptic_dynamics.csv"
    _write_csv(path, rows)
    return {"protocol": "synapse", "output": str(path), "rows": len(rows)}


def intrinsic_protocol(output_dir: Path) -> dict:
    from .physiology import intrinsic_response, save_response
    _, _, spec = _assets()
    protocol = spec["protocols"]["intrinsic"]
    rows = []
    for cell_type in (*DN_TYPES, "purkinje_cell", "io"):
        for current in protocol["current_delta_pA"]:
            response = intrinsic_response(cell_type, current_delta_pA=current,
                duration_ms=protocol["duration_ms"], transient_ms=protocol["transient_ms"])
            raw = save_response(response, output_dir / "raw" / "intrinsic" / cell_type / str(current))
            rows.append({"cell_type":cell_type,"current_delta_pA":current,**response["metrics"],
                         "raw_response":raw["raw_response"],"response_origin":response["response_origin"]})
    path=output_dir/"normal_intrinsic_metrics.csv"; _write_csv(path,rows)
    return {"protocol":"intrinsic","output":str(path),"rows":len(rows),"status":"simulated_not_biologically_validated"}


def rebound_protocol(output_dir: Path) -> dict:
    from .physiology import rebound_response, save_response
    _,_,spec=_assets(); protocol=spec["protocols"]["rebound"]
    rows=[]
    for cell_type in (*DN_TYPES,"io"):
        response=rebound_response(cell_type,protocol)
        raw=save_response(response,output_dir/"raw"/"rebound"/cell_type)
        rows.append({"cell_type":cell_type,**response["metrics"],"raw_response":raw["raw_response"],
                     "response_origin":response["response_origin"]})
    path=output_dir/"normal_rebound_metrics.csv";_write_csv(path,rows)
    return {"protocol":"rebound","output":str(path),"rows":len(rows),"status":"simulated_not_biologically_validated"}


def pc_timing_protocol(output_dir: Path, seed: int = 26050800) -> dict:
    from .physiology import pc_timing_response, save_response
    _,_,spec=_assets(); protocol=spec["protocols"]["pc_timing"]; rows=[]
    for synchrony in protocol["synchrony_fraction"]:
        for jitter in protocol["jitter_ms"]:
            for pause_ms in protocol["pause_duration_ms"]:
                response=pc_timing_response(seed=seed,synchrony=synchrony,jitter_ms=jitter,pause_ms=pause_ms)
                raw=save_response(response,output_dir/"raw"/"pc_timing"/f"s{synchrony}_j{jitter}_p{pause_ms}")
                rows.append({"cell_type":response["cell_type"],"synchrony_fraction":synchrony,"jitter_ms":jitter,
                    "pause_duration_ms":pause_ms,"input_event_count":sum(response["input_event_counts"]),
                    **response["metrics"],"raw_response":raw["raw_response"],"response_origin":response["response_origin"]})
    path=output_dir/"normal_pc_pause_transfer.csv";_write_csv(path,rows)
    return {"protocol":"pc-timing","output":str(path),"rows":len(rows),"status":"simulated_not_biologically_validated",
            "boundary":"Real DN_E input probe; does not validate the full network or identical input ISI distributions."}


def synapse_protocol(output_dir: Path) -> dict:
    from .physiology import synapse_response, save_response
    _,_,spec=_assets(); protocol=spec["protocols"]["synapse"]; rows=[]
    patterns=[]
    for interval in protocol["paired_pulse_interval_ms"]:
        patterns.append((f"paired_{interval}",[100.,100.+interval],300.+interval))
    for frequency in protocol["train_frequency_hz"]:
        for count in protocol["train_pulse_count"]:
            times=(100.+np.arange(count)*1000./frequency).tolist()
            patterns.append((f"train_{frequency}_{count}",times,times[-1]+200.))
    for cell_type in DN_TYPES:
        for label,times,duration in patterns:
            response=synapse_response(f"purkinje_to_{cell_type}",cell_type,event_times_ms=times,duration_ms=duration)
            raw=save_response(response,output_dir/"raw"/"synapse"/cell_type/label)
            rows.append({"cell_type":cell_type,"protocol":label,**response["metrics"],
                         "raw_response":raw["raw_response"],"response_origin":response["response_origin"]})
    path=output_dir/"normal_synaptic_dynamics.csv";_write_csv(path,rows)
    return {"protocol":"synapse","output":str(path),"rows":len(rows),"status":"simulated_not_biologically_validated",
            "boundary":"Actual configured NEST PC synapses. MF, local, NO and long-train independent validation remain required."}


def no_io_loop_protocol(output_dir: Path, seed: int = 26050800) -> dict:
    """Run open/closed NO->IO and excitation/inhibition timing controls."""
    import nest

    config, params, spec = _assets()
    io_model = config["simulations"]["nest_basal_activity"]["cell_models"]["io"]
    no_model = config["simulations"]["nest_basal_activity"]["cell_models"]["dn_inhibitory_nucleo_olivary"]
    protocol = spec["protocols"].get("no_io_loop", {})
    duration = float(protocol.get("duration_ms", 10000.0))
    weights = protocol.get("no_to_io_weight", [-0.0, -0.045, -0.08, -0.15])
    seed_count = int(protocol.get("seeds", 1))
    required_direction_runs = int(protocol.get("minimum_direction_runs", seed_count))
    rows = []
    for seed_index in range(seed_count):
        run_seed = seed + seed_index
        for excitation in (0.0, 50.0):
            for weight in weights:
                nest.ResetKernel()
                _install_model_module(nest)
                nest.resolution = 0.1
                nest.rng_seed = int(run_seed)
                io_constants = _normalized_constants(nest, io_model["model"], dict(io_model["constants"]))
                io_constants.update({
                    "I_e": float(params["params"]["I_e__io"]) + excitation,
                    "V_th": float(params["params"]["cell__io__V_th"]),
                    "lambda_0": float(params["params"]["cell__io__lambda_0"]),
                })
                no_constants = _normalized_constants(nest, no_model["model"], dict(no_model["constants"]))
                no_constants["I_e"] = float(params["params"]["I_e__dn_inhibitory_nucleo_olivary"])
                io = nest.Create(io_model["model"], params=io_constants)
                no = nest.Create(no_model["model"], 6, params=no_constants)
                recorder = nest.Create("spike_recorder")
                nest.Connect(io, recorder)
                if weight != 0.0:
                    nest.Connect(
                        no,
                        io,
                        conn_spec="all_to_all",
                        syn_spec={
                            "synapse_model": "tsodyks2_synapse",
                            "weight": float(weight),
                            "delay": float(protocol.get("delay_ms", 3.0)),
                            "receptor_type": 2,
                            "U": 0.5,
                            "x": 1.0,
                            "tau_rec": 50.0,
                            "tau_fac": 0.0,
                        },
                    )
                nest.Simulate(duration)
                times = np.asarray(recorder.events["times"], dtype=float)
                rate = spike_train_metrics(times, start_ms=1000.0, stop_ms=duration)["rate_hz"]
                rows.append({
                    "condition": "closed_loop" if weight else "open_loop",
                    "excitation_delta_pA": excitation,
                    "no_to_io_weight": weight,
                    "io_rate_hz": rate,
                    "seed": run_seed,
                })
    path = output_dir / "normal_no_io_loop.csv"
    _write_csv(path, rows)
    baselines = {
        row["seed"]: row["io_rate_hz"]
        for row in rows
        if row["excitation_delta_pA"] == 0.0 and row["condition"] == "open_loop"
    }
    closed_rates = {
        row["seed"]: row["io_rate_hz"]
        for row in rows
        if row["excitation_delta_pA"] == 0.0 and row["no_to_io_weight"] == -0.045
    }
    direction_pass_runs = sum(closed_rates[run_seed] < baselines[run_seed] for run_seed in baselines)
    open_guardrail_runs = sum(0.1 <= rate <= 3.0 for rate in baselines.values())
    closed_guardrail_runs = sum(0.1 <= rate <= 3.0 for rate in closed_rates.values())
    baseline = float(np.median(list(baselines.values())))
    closed = float(np.median(list(closed_rates.values())))
    manifest = {
        "protocol": "no-io-loop",
        "seed_count": seed_count,
        "open_loop_median_rate_hz": baseline,
        "closed_loop_median_rate_hz": closed,
        "direction_pass_runs": direction_pass_runs,
        "open_loop_guardrail_runs": open_guardrail_runs,
        "closed_loop_guardrail_runs": closed_guardrail_runs,
        "required_pass_runs": required_direction_runs,
        "direction_pass": (
            direction_pass_runs >= required_direction_runs
            and open_guardrail_runs >= required_direction_runs
            and closed_guardrail_runs >= required_direction_runs
        ),
        "target_open_loop_hz": [0.1, 3.0],
        "target_closed_loop_hz": [0.1, 3.0],
    }
    (output_dir / "normal_no_io_loop_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {"protocol": "no-io-loop", "output": str(path), **manifest}


def network_protocol(output_dir: Path) -> dict:
    path = output_dir / "normal_cross_seed_summary.csv"
    _write_csv(path, [{"model_id": "mainline.normal_v2_candidate", "required_seeds": 10, "completed_seeds": 0, "scientific_status": "pending_network_runs"}])
    return {"protocol": "network", "output": str(path), "status": "pending_network_runs"}


PROTOCOLS = {
    "intrinsic": intrinsic_protocol,
    "rebound": rebound_protocol,
    "pc-timing": pc_timing_protocol,
    "synapse": synapse_protocol,
    "no-io-loop": no_io_loop_protocol,
    "network": network_protocol,
}


def run_normal_v2_benchmark(protocol: str, output_dir: Path, *, seed: int = 26050800) -> dict:
    if protocol not in PROTOCOLS:
        raise ValueError(f"Unknown normal-v2 protocol: {protocol}")
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    result = PROTOCOLS[protocol](output_dir, seed=seed) if protocol in {"pc-timing", "no-io-loop"} else PROTOCOLS[protocol](output_dir)
    manifest_path = output_dir / "normal_benchmark_manifest.json"
    manifest = {"model_id": "mainline.normal_v2_candidate", "protocol": protocol, "status": result.get("status", "simulated_not_biologically_validated"), "result": result}
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**result, "manifest": str(manifest_path)}
