"""Build the cycle 12 evidence entry points without changing any underlying artifact."""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import numpy as np

from scripts.research import assemble_network_receipts as cycle10, check_network_inventory as census
from scripts.research import network_rescore, network_spike_support, record_network_regression as regression
from scripts.research.network_artifacts import RESEARCH, ROOT, SOURCE, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require

W = census.BASE
Z = cycle10.CYCLE
HISTORY = W/"history"
NAMES = ("backend_inventory.json","smoke_receipts.json","mechanism_exchange_receipt.json",
         "full_network_test_receipt.json")
FIXED = {
    **census.LOCKS,
    W/"inventory_01": "344dafc18e501b1f70707c92ce20adae0895f58ca5a8ce3985108c0d15b2de79",
    W/"mf_peer_check_01": "c806c6246a682637a5a3032197fa224223be4a24388e7ef44575ba7c3c67d8bd",
    W/"mf_check_02": "131184a1a0a40ffb56111d50f4c0789a48f7c145a37163805b250b001a4492cd",
    W/"tail_repair_01": "b07f26030c85a8603a0a2baf7470930e75a0a1f37f73315fec0c31cf8a5eaf60",
    W/"gate_02": "ced8aaa18359980a2c5b0ed765145369acc3ec4d9c29c20daad4495d9841ee31",
    W/"fine_long_01": "211e0a06970c75b7bdd25a199c42d129d9899c36acafa2e4c63d4ac1af0fd625",
    W/"regression_01": "4fda67c3e99234a24b345ccd8f5bf18ac417e28fd7fde482465638bba51a1dc1",
    Z/"current_01": "2a8e4121cac854d41bd1dc942096c30394f4425d4f38fe1a6a6e7326cabc439f",
    **{Z/k:v for k,v in cycle10.INPUTS.items()},
}
LISTS = {
    HISTORY: "a4da81fc7d1fcf9db4994f51cba38fe1e6255ffa0493537c8021dba4ee6caaa2",
    W/"tail_final_peer": "f69f902685a083b1c91081edd9c3447fadbd8726c77c0c4d125dad6fc6fffc02",
}


def ref(p):
    require(p.resolve()==p and p.is_file() and p.is_relative_to(RESEARCH),"unexpected evidence path")
    return dict(path=p.relative_to(RESEARCH).as_posix(),bytes=p.stat().st_size,sha256=hash_file(p))


def refs(*names):
    return [ref(W/k) for k in names]


def verify_list(folder, digest):
    path = folder/"SHA256SUMS"
    require(hash_file(path)==digest and path.resolve()==path,"list digest")
    checks = [r.split(maxsplit=1) for r in path.read_text().splitlines()]
    names = {n for _,n in checks}
    require(len(names)==len(checks) and names|{"SHA256SUMS"}=={f.name for f in folder.iterdir()},"list names")
    for expected,k in checks:
        require(ref(folder/k)["sha256"]==expected,"listed bytes "+k)
    return len(names)


def sources(payload, current):
    sha = payload["git_base"]
    require(len(sha)==40 and all(x in "0123456789abcdef" for x in sha),"source revision")
    files = payload["source_sha256"]
    if current:
        model = {p.relative_to(ROOT).as_posix() for p in SOURCE.rglob("*") if p.suffix in (".c",".json",".npz",".py")}
        require(model<=files.keys(), "new or omitted model sources")
    for k,expected in files.items():
        p = ROOT/k
        require(p.resolve()==p and p.is_relative_to(ROOT) and "raw" not in p.parts,"invalid source path")
        if current:
            require(hash_file(p)==expected,"present source "+k)
        data = subprocess.check_output(["git","show",sha+":"+k],cwd=ROOT)
        require(sha256(data).hexdigest()==expected,"Git source "+k)


def regression_check(test):
    p = W/"regression_01/pytest.txt"
    files = sorted(x for x in test["source_sha256"] if x.startswith("tests/unit/test_full_network_"))
    require(test["passed"] and test["returncode"]==0 and test["inputs_unchanged"] and test["historical_assets_verified"]
            and test["historical_assets"]==regression.assets() and len(test["historical_assets"])==12 and
            all(x["verified"] for x in test["historical_assets"]) and test["counts"]=={"passed":1433}
            and test["test_files"]==len(files)==61 and regression.test_files()==files
            and test["historical_signed_inhibitory_gate_passed"] is False and
            test["log_sha256"]==hash_file(p) and test["summary"]==p.read_text().splitlines()[-1],
            "regression provenance or historical status")


def case_checks(inv, smoke, verification, report):
    require(verification["engineering_checks"] and verification["neutral_all_array_matches"]==9 and
            verification["legacy_event_matches"]==12 and verification["motor_positive_controls"]==18 and
            verification["source_fingerprint"]==FIXED[census.NEW] and report["passed"] and
            report["entry_comparison"]["new_revision"]==inv["git_base"]==smoke["git_base"]==verification["source_commit"]
            and report["activity"]["comparisons"]==1800 and not report["simulations_executed"],"entry link")
    require(inv["default_disease"]=="SCA_unspecified" and inv["disease_status"]=="unparameterized_neutral"
            and not inv["behavior_model_connected"] and not inv["structure_is_biologically_validated"],
            "inventory boundary")
    require(len({r["case"] for r in smoke["receipts"]})==len(smoke["receipts"])==18 and
            smoke["all_computed"] and not smoke["failures"],"smoke count")
    for r in smoke["receipts"]:
        d = r["condition"].startswith("D")
        b = r["behavior"]
        require((r["disease_profile"],r["disease_status"])==(
            ("SCA_unspecified","unparameterized_neutral") if d else ("healthy","healthy_reference"))
            and not b["observed"] and not b["generated"] and b["incomplete"] and b["valid_steps"]==0
            and r["animal_count"]==0 and not r["biological_validation"] and not r["behavioral_prediction"]
            and not r["exposure_delivery"]["pressure_calibrated"],"condition boundary")


def historical_failures():
    old = census.read(W/"mf_check_02/receipt.json")
    peer = census.read(W/"mf_peer_check_01/receipt.json")
    fix = census.read(W/"tail_repair_01/receipt.json")
    late = census.read(W/"gate_02/receipt.json")
    independent = census.read(W/"tail_final_peer/readings.json")["summary"]
    require(old["checks_passed"] is False and not old["strict_port_checks_passed"] and old["spike_controls_passed"]
            and old["port_failure_count"]==30 and (old["checked_port_archives"],old["matched_port_archives"])==(28,22)
            and peer["all_cross_checks"] and peer["original_port_audit_passed"] is False
            and fix["passed"] and fix["reproduced_ports"]==30 and not fix["legacy_receipts_changed"]
            and late["passed"] and independent["cases"]==independent["passed"]==13
            and independent["checks"]==independent["rtol_pass"]==63, "lost failure history")
    return dict(original_port_audit_passed=False,archive_port_matches=22,archives_with_ports=28,
        failed_area_entries=30,shared_input_peer_comparisons=peer["comparisons"],
        receiver_histories_retested=fix["unique_receiver_histories"],intermediate_full_network_controls=2,
        latest_two_cell_control=independent,
        warning="Historical failures remain. The later targeted tests do not constitute a complete rerun.",
        evidence=refs("mf_check_02/receipt.json","mf_check_02/port_failures.json","mf_peer_check_01/receipt.json",
                      "tail_repair_01/receipt.json","gate_02/receipt.json","tail_final_peer/readings.json",
                      "tail_final_peer/SHA256SUMS"))

def exchange_controls(old, fine):
    require(old["all_conditions_sham"] and not old["acoustic_stimulation"] and
            not old["signed_mechanism_inference_allowed"] and not old["numerical_convergence_certified"]
            and old["trajectory_seed"]==202612271 and old["states"]==["DD","UD","DU","UU"]
            and old["interval_sensitivity"]["screens"]["isi_cv"]["interaction"]["threshold_reversal_in_any_setting"],
            "lost exchange limitations")
    for link in old["evidence"]+[r["original"] for r in old["settings"]]:
        require(link==ref(RESEARCH/link["path"]),"historical exchange evidence")
    legacy = {}
    for item in old["settings"]:
        solver,h = item["solver"],item["dt_ms"]
        path = RESEARCH/item["original"]["path"]
        with gzip.open(path) as fh:
            batch = json.load(fh)["state_receipts"]
        require(set(batch)==set(old["states"]),"missing state")
        for name,r in batch.items():
            require(r["seed"]==old["trajectory_seed"] and r["dt_ms"]==h and r["duration_ms"]==5000.
                    and r["condition"]=="D_sham" and r["numerics"]["membrane_solver"]==solver
                    and r["graph"]["topology_sha256"]==old["topology_sha256"]
                    and r["overrides"]["profile_name"]==name,"historical mismatch")
            legacy[solver,h,name] = r,path.parent/(name+".npz")
    require(len(legacy)==24 and fine["passed"] and not fine["extra_seeds"] and not fine["convergence_claim"],
            "comparison scope")
    summaries = []
    for r in fine["controls"]:
        code,h,state = r["solver"],r["dt_ms"],r["state"]
        a,p = legacy[code,h,state]
        folder = W/"fine_long_01"/f"{code}_{round(h*10000)}_{state}"
        b = census.read(folder/"record.json")
        require(r["passed"] and all(r["checks"].values()) and not any(
            row["violations"] or row["presence_changes"] for row in r["observations"].values()),
            "long control flags")
        require(a["overrides"]==b["overrides"] and a["condition"]==b["condition"] and
                a["seed"]==b["seed"] and a["command_clock"]==b["command_clock"] and
                a["spike_sha256"]==b["spike_sha256"]==r["raster_sha256"] and
                b["numerics"]["membrane_solver"]==code and b["dt_ms"]==h,"control identity")
        with np.load(p,allow_pickle=False) as arr,np.load(folder/"ports.npz",allow_pickle=False) as check:
            require(len(arr["events"])==r["events"] and np.array_equal(arr["events"],check["events"])
                    and sha256(check["events"].tobytes()).hexdigest()==r["raster_sha256"],"event mismatch")
        summaries.append(dict(solver=code,dt_ms=h,state=state,events=r["events"],raster_sha256=r["raster_sha256"],
            arrays=r["observations"],original_events=ref(p),comparison=ref(folder/"record.json"),
            compared_arrays=ref(folder/"ports.npz")))
    require([(a["solver"],a["dt_ms"],a["state"]) for a in summaries]==[
        ("euler",.025,"DD"),("exponential_midpoint",.05,"UU")],"control list")
    return dict(original_states_by_setting=24,controls_on_revised_kernel=2,complete_four_state_retest=False,
        additional_seeds=0,comparison_revision=fine["git_base"],same_state_version_checks=summaries,
        note="Two matched version controls only. All swap effects below retain their original input revision.",
        evidence=refs("fine_long_01/receipt.json","fine_long_01/sha256.json","fine_decay.md"))


def assemble(out):
    counts = {p.relative_to(RESEARCH).as_posix():network_rescore.verify_inputs(p,v) for p,v in FIXED.items()}
    for folder,digest in LISTS.items():
        counts[folder.relative_to(RESEARCH).as_posix()] = verify_list(folder,digest)
    for k in NAMES:
        require((HISTORY/k).read_bytes()==(Z/"current_01"/k).read_bytes(),"old alias "+k)
    test = census.read(W/"regression_01/full_network_test_receipt.json")
    smoke = census.read(census.NEW/"smoke_receipts.json")
    inv = census.read(census.NEW/"backend_inventory.json")
    checked = census.read(census.CHECK/"receipt.json")
    report = census.read(W/"inventory_01/receipt.json")
    old = census.read(HISTORY/"mechanism_exchange_receipt.json")
    fine = census.read(W/"fine_long_01/receipt.json")
    for payload in (test,smoke,inv,checked,report,old,fine):
        require(payload["animal_count"]==0 and not payload["biological_validation"],"invalid scope")
        sources(payload,payload is not old)
    regression_check(test)
    case_checks(inv,smoke,checked,report)
    require(inv["git_base"]==fine["git_base"] and inv["contract"]["topology_sha256"]==old["topology_sha256"],
            "model identity")
    maint = exchange_controls(old,fine)
    previous = historical_failures()
    provenance = context(__file__,census.__file__,cycle10.__file__,regression.__file__,
             network_rescore.__file__,network_spike_support.__file__,
             *(d/"sha256.json" for d in FIXED),*(d/"SHA256SUMS" for d in LISTS))
    meta = dict(assembly_base=provenance["git_base"],evidence_label="engineering",biological_validation=False,
                origin_and_counts=ref(W/"inventory_01/receipt.json"),prior_aliases=ref(HISTORY/"SHA256SUMS"))
    table = census.populations(inv)
    require([{k:str(v) for k,v in row.items()} for row in table]==census.table(W/"inventory_01/populations.csv"),
            "typed input sources disagree with recorded text")
    save(out/NAMES[0],dict(inv,maintenance=meta,archived_original=ref(census.NEW/NAMES[0]),
        supporting=refs("entry_01/backend.npz","entry_check_01/receipt.json","entry_check_01/pathways.csv",
            "entry_check_01/arrivals.csv","inventory_01/pathways.csv",
            "inventory_01/populations.csv","inventory_01/windows.csv","path_01/paths.csv",
            "path_01/receipt.json","history/backend_inventory.json")+
            [ref(RESEARCH/"cycle_11/mf_peer/mf_origin_review_zh.md")],
        pathway_activity=report["activity"],source_table=table,
        address_count_scope="Address rows include 448 disabled IO rows. MF to PC is a legacy granule proxy.",
        delivery_scope="IO self-population pathway disabled. Golgi lacks graph inputs. Encoders lack generated feedback."))
    save(out/NAMES[1],dict(smoke,maintenance=meta,independent_check=True,passed=True,
        archived_original=ref(census.NEW/NAMES[1]),observed_source="engineering",previous_ports=previous,
        independent_scope="Offline engineering checks only. The H/D comparison is an unparameterized null control.",
        version_comparison=report["entry_comparison"],
        cross_check={k:checked[k] for k in ("engineering_checks","trajectories","motor_positive_controls",
            "legacy_event_matches","neutral_all_array_matches","max_scaled_error","calibrated_acoustics")},
        supporting=refs("entry_01/sha256.json","entry_check_01/receipt.json","entry_check_01/checked.csv",
            "entry_check_01/motor.csv","inventory_01/cases.csv","inventory_01/array_changes.csv",
            "inventory_01/receipt_changes.csv","history/smoke_receipts.json")))
    save(out/NAMES[2],dict(old,maintenance=meta,archived_original=ref(HISTORY/NAMES[2]),version_controls=maint))
    save(out/NAMES[3],dict(test,maintenance=meta,original=ref(W/"regression_01"/NAMES[3]),
                           transcript=ref(W/"regression_01/pytest.txt")))
    save(out/"receipt.json",dict(provenance,input_file_counts=counts,entry_files=list(NAMES),
        original_reports_changed=False,engineering_only=True,source_aliases_written=False))
    index(out)
    print("verified",len(counts),"archives, four local entries",test["summary"])
    print("historical inhibitory test",test["historical_signed_inhibitory_gate_passed"],
          "historical MF port audit",previous["original_port_audit_passed"])
    print("original state trajectories",maint["original_states_by_setting"],
          "revision controls",maint["controls_on_revised_kernel"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    assemble(fresh(parser.parse_args().output))
