"""Small real-NEST integration checks for the 2026-10 modeling fixes.

Engineering verification only. Does not establish normal biology or TUS efficacy.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import sys

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "legacy_runtime"))

import nest
import run_batch_tus as runtime
from dn_sca_tus.stimulation.mechanistic import load_mechanistic_protocol
from dn_sca_tus.stimulation.mechanistic_runtime import build_mechanistic_runtime_plan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    nest.set_verbosity("M_ERROR")
    nest.Install(os.environ["DNSCA_CEREBMODULE_PATH"])
    path = ROOT / "assets/protocols/dn_tus/mechanistic_v3/biphasic_enhancement_then_post_suppression_v3.json"
    protocol = load_mechanistic_protocol(path, evidence_mode="hypothesis-only")
    config = yaml.safe_load((ROOT / "models/mainline/normal_v2.yaml").read_text())
    params = json.loads((ROOT / "models/mainline/normal_v2_parameters.json").read_text())["params"]
    records = {}
    for label, ablations, mode in (
        ("base", (), "direct_only"),
        ("fast_off", ("fast_mechano_excitation_off",), "direct_only"),
        ("both_off", ("direct_all_off", "sensory_all_off"), "direct_plus_sensory"),
        ("sham", (), "all_off"),
    ):
        nest.ResetKernel()
        nest.Install(os.environ["DNSCA_CEREBMODULE_PATH"])
        nest.SetKernelStatus({"resolution": .1, "rng_seed": 261011, "local_num_threads": 1})
        gids = {}
        meters = {}
        spikes = {}
        defaults = nest.GetDefaults(runtime.MECHANISTIC_NEST_MODEL)
        for cell in runtime.MECHANISTIC_DN_CELL_TYPES:
            constants = {k:v for k,v in config["simulations"]["nest_basal_activity"]["cell_models"][cell]["constants"].items() if k in defaults}
            constants["I_e"] = params[f"I_e__{cell}"]
            nodes = nest.Create(runtime.MECHANISTIC_NEST_MODEL, params=constants)
            gids[cell] = nodes.tolist()
            meters[cell] = nest.Create("multimeter", params={"interval": 1., "record_from":["V_m","I_fast","I_K_US","I_GABA_tonic"]})
            spikes[cell] = nest.Create("spike_recorder")
            nest.Connect(meters[cell], nodes); nest.Connect(nodes, spikes[cell])
        plan = build_mechanistic_runtime_plan(replace(protocol, active_ablations=ablations), mode=mode)
        _, _, _, _, metadata = runtime.inject_mechanistic_tus(nest, gids, mode=mode, config={}, runtime_plan=plan)
        nest.Simulate(4500.)
        records[label] = {"effective_parameters": metadata["effective_neuron_parameters"], "cells":{}}
        for cell in gids:
            events = meters[cell].events
            row = {key: np.asarray(events[key]).tolist() for key in ("V_m","I_fast","I_K_US","I_GABA_tonic")}
            row["spikes_ms"] = np.asarray(spikes[cell].events["times"]).tolist()
            records[label]["cells"][cell] = row
    checks = {}
    for cell in runtime.MECHANISTIC_DN_CELL_TYPES:
        base = records["base"]["cells"][cell]
        off = records["fast_off"]["cells"][cell]
        sham = records["sham"]["cells"][cell]
        both = records["both_off"]["cells"][cell]
        checks[cell] = {
            "fast_baseline_nonzero": bool(np.any(base["I_fast"])),
            "fast_ablation_current_zero": bool(np.all(np.asarray(off["I_fast"]) == 0)),
            "potassium_current_observed": bool(np.any(base["I_K_US"])),
            "asset_reversal_readback_minus90": records["base"]["effective_parameters"][cell]["readback"]["E_K_US"] == [-90.],
            "all_off_same_vm_and_spikes_as_sham": both == sham,
        }
    # Direct current law check at the actual recorded Vm, avoiding a nominal-Vm approximation.
    nest.ResetKernel(); nest.Install(os.environ["DNSCA_CEREBMODULE_PATH"]); nest.resolution = .1
    cell = nest.Create(runtime.MECHANISTIC_NEST_MODEL, params={"E_K_US":-90., "V_m":-60.})
    meter = nest.Create("multimeter", params={"interval":.1,"record_from":["V_m","I_K_US"]})
    nest.Connect(meter, cell)
    runtime._create_step_transport(nest, times_ms=np.array([0.,.1,2.]), values=np.array([0.,1.,0.]),
                                   receptor_type=2, target_gids=cell.tolist(), resolution_ms=.1)
    nest.Simulate(3.)  # Include the transport connection's delay.
    events = meter.events
    active = np.abs(events["I_K_US"]) > 0
    error = float(np.max(np.abs(np.asarray(events["I_K_US"])[active] - (-90. - np.asarray(events["V_m"])[active]))))
    passed = all(all(row.values()) for row in checks.values()) and error < 1e-8
    result = {"scope":"engineering_real_NEST_only", "passed":passed,
              "cell_checks":checks,"one_ns_current_law_max_error_pA":error,
              "nest_version":nest.__version__,"raw_small_cell_traces":records}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='raw_small_cell_traces'},indent=2))
    if not passed: raise SystemExit(1)


if __name__ == "__main__":
    main()
