"""Inspect the existing healthy worker immediately before simulation.

From the repository root, source scripts/activate_arm64_env.sh, then run
.venv/bin/python research/healthy_closed_loop_optimization/readback_parameters.py /tmp/dn_parameters.json
The two sentinel weights exist only in a disposable in-memory copy of the graph.
"""

import argparse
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
RUN = ROOT / "research/modeling_revision_execution_v1/full_network_smoke/20261011T084316Z-mainline-normal_v2_candidate"
YAML = ROOT / "models/mainline/normal_v2.yaml"
PARAMS = ROOT / "models/mainline/normal_v2_parameters.json"
EG = "eglif_cond_alpha_multisyn_ca"
MF = "mossy_fibers"
DN = "dn_excitatory_glutamatergic"


class SnapshotComplete(BaseException):
    """Exit the disposable worker after inspecting the graph, before Simulate."""


def counts(values):
    values, multiplicities = np.unique(np.atleast_1d(values), return_counts=True)
    return {str(value): int(n) for value, n in zip(values, multiplicities)}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(output, scratch):
    sys.path.insert(0, str(ROOT / "legacy_runtime"))
    from dn_sca_tus.runtime_compat import apply_runtime_compatibility

    apply_runtime_compatibility()
    import auto_tune
    import run_batch_tus

    original = run_batch_tus._apply_param_overrides
    definition = yaml.safe_load(YAML.read_text())
    model = definition["simulations"]["nest_basal_activity"]
    cell_keys = {key for pop in model["cell_models"].values() for key in pop.get("constants", {})}
    cell_keys.update("m_T h_T m_VGCC Ca_real I_adap I_dep r E_rev3 E_rev4 tau_syn4 V_min g_Ca_T V_half_T k_mT tau_m_T V_half_hT k_hT tau_h_T".split())
    probe = {
        "model": "mainline.normal_v2_candidate",
        "purpose": "仿真前软件参数回读；无动物结局，未推进仿真时间。",
        "stage": "run_tus_simulation → adapter.prepare → _apply_param_overrides 之后，nest.Simulate 之前",
        "seed_python_nest": [26101101, 26101102],
        "sources_sha256": {},
    }
    for file in [YAML, PARAMS, RUN / "worker_config.json", RUN / "data/input_scaffold.hdf5",
                 ROOT / "assets/nest_module/cerebmodule.so", ROOT / "legacy_runtime/auto_tune.py",
                 ROOT / "legacy_runtime/run_batch_tus.py",
                 ROOT / "legacy_runtime/cerebellar_models/nest_models/eglif_cond_alpha_multisyn_ca.nestml"]:
        probe["sources_sha256"][str(file.relative_to(ROOT))] = sha256(file)

    def inspect(nest, gids, params, **options):
        # Device fingerprints depend on pre-override rates. Retain node identity across the change.
        devices = auto_tune._identify_poisson_target_nodes(nest)
        report = original(nest, gids, params, **options)
        probe["nest_version"] = nest.__version__
        probe["resolution_ms"] = nest.resolution
        probe["worker_readback"] = report["readback_validation"]
        probe["defaults"] = {}
        for name, keys in [(EG, cell_keys), ("iaf_cond_alpha", "C_m g_L E_L V_m V_th V_reset t_ref E_ex E_in tau_syn_ex tau_syn_in I_e".split()),
                           ("tsodyks2_synapse", "U u x weight delay tau_rec tau_fac".split())]:
            all_defaults = nest.GetDefaults(name)
            probe["defaults"][name] = {key: all_defaults[key] for key in sorted(keys)}
        probe["population_sizes"] = {name: len(ids) for name, ids in gids.items() if ids}
        probe["cell_values_and_counts"] = {}
        for name, ids in gids.items():
            if ids and name != MF:
                nodes = nest.NodeCollection(list(ids))
                probe["cell_values_and_counts"][name] = {key: counts(nodes.get(key)) for key in sorted(cell_keys)}
        probe["connections_by_path"] = {}
        for key, spec in model["connection_models"].items():
            edge = definition["connectivity"][key]
            source = edge["presynaptic"]["cell_types"][0]
            target = edge["postsynaptic"]["cell_types"][0]
            conn = nest.GetConnections(nest.NodeCollection(list(gids[source])), nest.NodeCollection(list(gids[target])))
            raw = conn.get()
            # Compare the raw NEST receptor vector directly. Never use the function under audit to select data.
            yaml_port = spec["synapses"][0]["receptor_type"]
            mask = np.asarray(raw["receptor"]) == yaml_port - 1
            assert mask.any(), key
            fields = ["receptor", "weight", "delay", "U", "u", "x", "tau_rec", "tau_fac", "synapse_model"]
            summary = {k: counts(np.asarray(raw[k])[mask]) for k in fields if k in raw}
            probe["connections_by_path"][key] = {"yaml_receptor_type": yaml_port, "count": int(mask.sum()), **summary}
        probe["poisson_device_values"] = {}
        for name, ids in devices.items():
            nodes = nest.NodeCollection(sorted(ids))
            target_name = model["devices"][name]["targetting"]["cell_models"][0]
            biological = nest.GetConnections(nodes, nest.NodeCollection(list(gids[target_name])))
            probe["poisson_device_values"][name] = {"id": sorted(ids), "rate_Hz": counts(nodes.get("rate")),
                "start_ms": counts(nodes.get("start")), "stop_ms": counts(nodes.get("stop")),
                "target": target_name, "weights": counts(biological.get("weight")), "delays_ms": counts(biological.get("delay"))}
        mf_edges = nest.GetConnections(nest.NodeCollection(list(gids[MF])), nest.NodeCollection(list(gids[DN])))
        receptor = np.asarray(mf_edges.get("receptor"))
        def weights():
            w = np.asarray(mf_edges.get("weight"))
            return {str(r): counts(w[receptor == r]) for r in (0, 2)}
        base = "w__mossy_fibers_to_dn_excitatory_glutamatergic"
        audit = {"raw_receptor_counts": counts(receptor), "initial_weights_by_receptor": weights(),
                 "filter_counts": {str(r): len(auto_tune._filter_receptor(mf_edges, r)) for r in (0, 2)}}
        original(nest, gids, {base: 1.25})
        audit["after_setting_fast_only_1.25"] = weights()
        original(nest, gids, {base + "_slow": 1.75})
        audit["after_setting_slow_only_1.75"] = weights()
        audit["expected_after_fast"] = {"0": {"1.25": int((receptor == 0).sum())}, "2": audit["initial_weights_by_receptor"]["2"]}
        audit["expected_after_slow"] = {"0": {"1.25": int((receptor == 0).sum())}, "2": {"1.75": int((receptor == 2).sum())}}
        audit["independent_override_passed"] = audit["expected_after_fast"] == audit["after_setting_fast_only_1.25"] and audit["expected_after_slow"] == audit["after_setting_slow_only_1.75"]
        # Proposed repair for the audited backend: single full-length write retaining every non-target weight.
        # Require exact cardinality before writing; compare raw values afterward.
        def guarded_port_write(port, new_value, expected_n):
            current = np.atleast_1d(mf_edges.get("weight")).astype(float)
            raw_port = np.atleast_1d(mf_edges.get("receptor"))
            selected = raw_port == port
            if current.shape != raw_port.shape or expected_n <= 0 or int(selected.sum()) != expected_n:
                raise ValueError("Unexpected number of connections for requested receptor")
            requested = np.where(selected, new_value, current)
            mf_edges.set(weight=requested.tolist())
            if not np.array_equal(np.atleast_1d(mf_edges.get("weight")), requested):
                raise RuntimeError("Port-isolated weight write failed readback")

        with h5py.File(scaffold_copy, "r") as scaffold:
            expected = scaffold["connectivity"]
            n_fast = int(expected[base[3:]].attrs["len"])
            n_slow = int(expected[base[3:] + "_slow"].attrs["len"])
        audit["expected_counts_from_scaffold"] = {"0": n_fast, "2": n_slow}
        # Return the disposable graph to its original values before trying this alternative.
        mf_edges.set(weight=1.5)
        guarded_port_write(0, 1.25, n_fast)
        audit["guarded_after_fast"] = weights()
        guarded_port_write(2, 1.75, n_slow)
        audit["guarded_after_slow"] = weights()
        weights_before_missing = weights()
        try:
            guarded_port_write(99, 6.25, 1)
        except ValueError:
            audit["absent_port_rejected_without_mutation"] = weights_before_missing == weights()
        else:
            raise RuntimeError("Absent receptor was accepted")
        audit["guarded_write_passed"] = (
            audit["guarded_after_fast"] == audit["expected_after_fast"]
            and audit["guarded_after_slow"] == audit["expected_after_slow"]
            and audit["absent_port_rejected_without_mutation"]
        )
        if not audit["guarded_write_passed"]:
            raise RuntimeError("Guarded write changed an unintended receptor or connection")
        probe["MF_port_counterfactual"] = audit
        output.write_text(json.dumps(probe, ensure_ascii=False, indent=2) + "\n")
        raise SnapshotComplete()

    config = json.loads((RUN / "worker_config.json").read_text())
    scaffold_copy = scratch / "input_scaffold.hdf5"
    shutil.copyfile(RUN / "data/input_scaffold.hdf5", scaffold_copy)
    os.environ["DNSCA_LEGACY_MANIFEST"] = str(scratch / "manifest.jsonl")
    config.update(selected_hdf5=str(scaffold_copy), search_pattern=str(scaffold_copy), params_json_path=str(PARAMS),
                  output_dir_basal=str(scratch), output_dir_tus=str(scratch))
    run_batch_tus.TUS_CONFIG.update(config)
    run_batch_tus._apply_param_overrides = inspect
    try:
        run_batch_tus.run_tus_simulation()
    except SnapshotComplete:
        return
    raise RuntimeError("Parameter hook did not run")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New JSON file under the system temporary directory")
    args = parser.parse_args()
    output = args.output.resolve()
    tmp = Path(tempfile.gettempdir()).resolve()
    if output.exists() or not output.is_relative_to(tmp) or output.is_relative_to(ROOT):
        parser.error("Choose a new output file under the system temporary directory")
    with tempfile.TemporaryDirectory(dir=tmp) as folder:
        old_cwd = Path.cwd()
        try:
            os.chdir(folder)
            snapshot(output, Path(folder))
        finally:
            os.chdir(old_cwd)
    print(output)


if __name__ == "__main__":
    main()
