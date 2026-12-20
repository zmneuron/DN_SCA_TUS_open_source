"""Assemble versioned engineering receipts in a new folder without replacing any original."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from scripts.research import network_rescore as audit
from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require

CYCLE = RESEARCH / "cycle_10"
INPUTS = {
    "late_01":"8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3",
    "late_check_02":"ba398a7fd11557825c92c3c32217efd0908c0cac1a56fa68dad02b79b276aa35",
    "entry_01":"c66d6948d45825b029af458b7c9922368d7a189b71a7462c57c7d7df3aa2e9e4",
    "entry_check_01":"ff08f4a324883505ef0998f901814650cd4379e4c91568462791df34a081b7e2",
    "interface_02":"97937251c64f0eabacaa48e0294be7ca82973473098d05371854e0518858f433",
    "selection_01":"38b12c1b2303cf4132d8c1d13750a02e66454233ee0b258667077a6ac7673730",
    "timing_pairs_01":"93e9054537eae52c7cf454d19dc7438f2a2da519af74cfb4414c407e053cd667",
}


def read(path):
    return json.loads((CYCLE/path).read_text())


def ref(path):
    item=CYCLE/path
    return dict(path=item.relative_to(RESEARCH).as_posix(),sha256=hash_file(item),bytes=item.stat().st_size)


def write_exchange(out,meta):
    trials=read("late_01/receipt.json")
    offline=read("late_check_02/receipt.json")
    interface=read("interface_02/receipt.json")
    joint=read("interface_02/joint.json")
    require(trials["all_computed"] and not trials["acoustic_exposure"] and
            offline["arithmetic_checks"] and offline["source_digest"]==INPUTS["late_01"] and
            interface["engineering_checks"] and interface["support_report_sha256"]==hash_file(CYCLE/"interface_02/joint.json")
            and interface["source_commit"]==trials["git_base"]==offline["source_commit"] and
            read("selection_01/receipt.json")["complete"], "incomplete exchange evidence")
    settings=[]
    for item in trials["grid"]:
        require(item["complete"] and item["seed"]==202612271, "missing or unmatched trajectory")
        settings.append(dict(solver=item["solver"],dt_ms=item["dt_ms"],maximum_hG_over_C=item["max_q"],
                             original=ref("late_01/"+item["directory"]+"/exchange.json.gz")))
    lat=joint["populations"]["Lat_E_L"]
    require(len(settings)==joint["settings"]==6 and joint["scope"]=="across_settings_and_states"
            and lat["screens"]["isi_cv"]["interaction"]["threshold_reversal_in_any_setting"],
            "missing sign warning")
    rows=[]
    with (CYCLE/"late_check_02/fixed.csv").open() as f:
        for r in csv.DictReader(f):
            if r["population"]!="Lat_E_L":
                continue
            def value(field):
                return float(r[field]) if r[field] else None
            rows.append(dict(metric=r["metric"],solver=r["solver"],dt_ms=value("dt_ms"),
                 n_common=int(r["n_common"]),gid_sha256=r["gid_sha256"],
                 readouts={s:value(s) for s in ("DD","UD","DU","UU")},
                 **{k:value(k) for k in ("delta_input","delta_intrinsic","delta_total","interaction")}))
    require(len(rows)==42 and all(r["n_common"]==225 for r in rows if r["metric"]=="firing_rate_hz"),
            "missing fixed comparison")
    save(out/"mechanism_exchange_receipt.json",dict(meta,schema="engineering-population-swap/3",
         fixture="synthetic_pc_peak_and_intrinsic_bias",record_type="offline_reexpression_of_frozen_events",
         original_model_commit=trials["git_base"],trajectory_seed=202612271,structure_seed=20261219,
         topology_sha256=offline["topology"],primary_population="Lat_E_L",
         window_ms=[2000.,5000.],events="left-open right-closed; complete ISI only",
         axes=dict(input={"D":{"pc_to_lat_peak_nS":1.1},"U":{"pc_to_lat_peak_nS":.9}},
                   intrinsic={"D":{"Lat_E_L_bias_setting_pA":185},"U":{"Lat_E_L_bias_setting_pA":190}}),
         states=["DD","UD","DU","UU"],delta_input="UD-DD",delta_intrinsic="DU-DD",delta_total="UU-DD",
         interaction="UU-UD-DU+DD", acoustic_stimulation=False, all_conditions_sham=True,
         primary_metric="isi_cv", primary_math_min_spikes=3, settings=settings,
         selection_rule="Fixed GIDs across all states, solvers and steps per metric; output-dependent selection.",
         selected_population_fixed=rows,interval_sensitivity=lat,
         denominator_counterexample=interface["counterexample"],numerical_convergence_certified=False,
         signed_mechanism_inference_allowed=False, label_scope="D and U mark synthetic axes only.",
         limitations=["One engineering seed", "Sign depends on denominator, endpoint and window",
                      "No calibrated disease, treatment, paired animals or behavioral outcomes"],
         evidence=[ref(p) for p in ("late_protocol.md","late_01/sha256.json","late_check_02/receipt.json",
                   "late_check_02/fixed.csv","late_check_02/signs.csv","late_check_02/projection.csv",
                   "support_peer/REPORT_zh.md","support_peer/SHA256SUMS","selection_01/contributions.csv",
                   "selection_01/gap_comparisons.csv","interface_02/joint.json","interface_02/receipt.json")]))


def assemble(out, regression, digest):
    receipts = {key:audit.verify_inputs(CYCLE/key,value) for key,value in INPUTS.items()}
    audit.verify_inputs(regression,digest)
    test=json.loads((regression/"full_network_test_receipt.json").read_text())
    require(test["passed"] and test["inputs_unchanged"] and test["historical_assets_verified"] and
            test["log_sha256"]==hash_file(regression/"pytest.txt") and
            test["historical_signed_inhibitory_gate_passed"] is False,"test or legacy status")
    for key,expected in test["source_sha256"].items():
        require(hash_file(ROOT/key)==expected,"tested sources changed: "+key)
    meta=context(__file__,audit.__file__,regression/"sha256.json",*(CYCLE/p/"sha256.json" for p in INPUTS))
    checked=read("entry_check_01/receipt.json")
    smoke=read("entry_01/smoke_receipts.json")
    inventory=read("entry_01/backend_inventory.json")
    timing=read("timing_pairs_01/receipt.json")
    require(checked["engineering_checks"] and checked["legacy_event_matches"]==12 and
            checked["neutral_all_array_matches"]==9 and checked["motor_positive_controls"]==18 and
            timing["arithmetic_checks"] and checked["source_commit"]==inventory["git_base"]==smoke["git_base"],
            "entry checks incomplete")
    for key,expected in inventory["source_sha256"].items():
        require(hash_file(ROOT/key)==expected,"entry sources changed: "+key)
    require(smoke["all_computed"] and not smoke["failures"] and len(smoke["receipts"])==18,"missing receipt")
    inv=dict(inventory, archived_original=ref("entry_01/backend_inventory.json"),
        supporting=[ref(p) for p in ("entry_01/backend.npz","entry_check_01/receipt.json",
                   "entry_check_01/pathways.csv","entry_check_01/arrivals.csv","history/backend_inventory.json")],
        address_count_scope="Addresses include a zero-weight IO pathway. Delivery depends on activity and release.")
    save(out/"backend_inventory.json",inv)
    save(out/"smoke_receipts.json",dict(smoke,independent_check=True,passed=True,
        archived_original=ref("entry_01/smoke_receipts.json"),observed_source="engineering",
        supporting=[ref(p) for p in ("entry_01/sha256.json","entry_check_01/receipt.json",
              "entry_check_01/checked.csv","entry_check_01/motor.csv","timing_pairs_01/comparisons.csv")],
        independent_scope="Offline engineering cross-check of inputs, rasters, port histories and handoff clocks."))
    write_exchange(out,meta)
    save(out/"full_network_test_receipt.json",dict(test,original=ref(regression.relative_to(CYCLE)/"full_network_test_receipt.json"),
                                                   transcript=ref(regression.relative_to(CYCLE)/"pytest.txt")))
    save(out/"receipt.json",dict(meta,input_file_counts=receipts,test_fingerprint=digest,
            engineering_only=True,source_aliases_written=False,original_reports_changed=False))
    index(out)
    print("four maintenance records assembled",test["summary"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--regression",type=Path,required=True)
    p.add_argument("--sha256",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    assemble(fresh(a.output),a.regression.resolve(),a.sha256)
