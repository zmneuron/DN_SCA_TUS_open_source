"""Assemble cycle 13 local entry points. This never replaces existing files."""
import argparse
import json
from pathlib import Path

from scripts.research import assemble_network_cycle12 as previous
from scripts.research import network_rescore as audit, record_network_regression as regression
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require

HERE = RESEARCH/"cycle_13"
HISTORY = HERE/"history"
HISTORY_SHA = "85b06fac0c583de17893fb6890994951f328300a6fcbe21f7f4a4dd4e1655dd4"
PRIOR = RESEARCH/"cycle_12/current_02"
PRIOR_SHA = "c4e9a0eb03e25a2b820fd8ba233122b6eda3dc49614c6d9579734da7c6b3146d"
PINS = {
    "interaction_review_01":"eaf7aacf447ab519700d486c0322c3ce1282be96d99d8f8ea5dcd4e9358f109d",
    "entry_01": "7893823558ca63dd4664c7dcb22a6b1a2522a9be668cea835cfc74e50a92d146",
    "entry_check_01": "b9e4d154a1699058ca4ed29be5056d08b5155dfd03c505b91d9f7b0b5ba7a608",
    "entry_compare_01": "6ae61c3c87992bf93b4ea7cdef97fd7b84b347aafb9fd220ba622fedbefd33b5",
    "regression_01": "9318d2639fcb2256581f4637f45d4611eee56d85432eba70517d5889b306a0ff",
    "fixed_clock_01": "0b7230ea8261858466fb1e5fe78a58d4720ea3837ca8152e0bb344a2ec6238ac",
    "fixed_clock_check_01": "bbd5fba96b8a81092048df425672de66bf56608b8763521a103a836b6e87e6ad",
    "fixed_clock_compare_01": "46f72495d0eb22ff51143e8d62ee6293498ea6fd0347bf67f054554180622ed4",
    "fixed_clock_vector_02": "05eb32731403369ec823c72f1f3e6a91a8047785a9da4bd979206e997ed94bdd",
    "fixed_clock_figure_02": "9f02535f06b0eda8728b9790d78a0c3219127e7844270204d5d8f16fd277eabe",
    "flow_check_01": "78231b2d1b3b8901a2227a4222c9a5e95ae5f76e0b410972a944813c29ddbecf",
    "acquisition_readback_01": "13b1706e335194cb6d1a9f3bfad1aae2a4da277bf07d0615d1c9cee8e212c57a",
    "acquisition_peer_02": "3d7c66ab8a05bc9d878ee549ed024fcbb73240cec56903050365b382067c796d",
    "long_train_01": "458d5ebf655c0c67189cdd4806c6d18c3ad398d675705c6285408d23d620fe13",
    "joint_check_01": "f3ed47081ead92bb2bb7d0b1c81d9cf464b4185d6e7c91aa26f99dd4927065ba",
    "charge_check_01": "69b4bb89d2bc3d1d83479d411fd7a137a455f149713b5ef128f12da7b7fd9f97",
    "io_cross_01": "909f40079309518d79d4b2319ba749d38219b11ef1faca5585e128532a09cdc4",
    "mf_grid_check_01": "fd3280f4464be066d167ad7b6a6033f8016f59d84d7c49cc272fff043314257c",
    "route_check_01": "660161b9804785e6be6ad5a941b4d5ed5534449a2f5c2bf52191f3dab6a979a5",
    "route_grid_check_01": "7db96fb7951e581dcfff19517f3f787a2d8bc2dacd7e689da16f510533d14ac9",
    "vector_01": "a13a58a4a9747413411017e302f03495f1abc401200e2cf93118e8935207fb93",
    "scalar_check_01": "f539c032c2ce1c190a264fccbc9b16c973638ebe67521c3f4758fb682ae4293f",
    "clamp_check_01": "04652ed4bcda3e13ca610ca6c3ac4d2b3103118fc523788d8ce33c663c71355d",
    "delivery_check_01": "e3b517d09d6e60d33b3c80981df7e69732bfb270b70f0e42afa7e06481d1f321",
    "dossier_control_01": "c57926fd2296f41feae1da493057b3e5ac0e0b28dc26c1faa2ef42f7be6c8abe",
    "native_01": "5734801daf1e1e6e7a46d98dbdfd285dd361fd65c88f4c33cab6f3ad59bded7b",
    "registration_01": "227554841c3e8ac5bb7280fa03b5ddca9188c818fe7dc2ede431d7f46dbb91ed",
    "acquisition_grid_01": "10cbd98255b7d4addb5f6ccd40a83ea7469421dd715e6585d52a12ffbdf3c364",
    "figures_01/support": "27dea06213856594703349c934a1397659333bc9824f1877e68419481f669e9b",
    "figures_02/entry": "2229dda5970558612aecb0d5b48a84bae57fea941558e072078abc1a14597ee0",
    "figures_02/routes": "4e2342c9f8ccf0767b7c82351f73b1afe04ba5d7c92cd03fe74ddb5ca59ee8b5"
}
NAMES = previous.NAMES
ref = previous.ref


def refs(*paths):
    return [ref(HERE/p) for p in paths]


def read(folder, name="receipt.json"):
    return json.loads((HERE/folder/name).read_bytes())


def check_previous():
    audit.verify_inputs(PRIOR,PRIOR_SHA)
    previous.verify_list(HISTORY,HISTORY_SHA)
    require(hash_file(HISTORY/"receipt_index.json") ==
            "44ccd2da90eefed70500d6b075881f7b314e480a92d9bdd6e525a82bdd8e7f1a","previous index")
    for k in NAMES:
        require((HISTORY/k).read_bytes()==(PRIOR/k).read_bytes(),"previous entry "+k)
    return [read("history",k) for k in NAMES]


def check_inputs():
    counts={folder:audit.verify_inputs(HERE/folder,pin) for folder,pin in PINS.items()}
    inv=read("entry_01",NAMES[0])
    smoke=read("entry_01",NAMES[1])
    tests=read("regression_01",NAMES[3])
    report=read("entry_check_01")
    version=read("entry_compare_01")
    for record in (inv,smoke,tests,report,version):
        previous.sources(record,current=True)
        require(record["animal_count"]==0 and record["biological_validation"] is False,"scope")
    require(tests["passed"] and tests["counts"]=={"passed":2191}
            and tests["test_files"]==len(regression.test_files())==76 and not tests["returncode"]
            and tests["inputs_unchanged"] and tests["historical_assets_verified"]
            and not tests["historical_signed_inhibitory_gate_passed"]
            and tests["historical_assets"]==regression.assets()
            and tests["log_sha256"]==hash_file(HERE/"regression_01/pytest.txt")
            and tests["summary"]==(HERE/"regression_01/pytest.txt").read_text().splitlines()[-1],
            "failed regression or missing prior failure")
    require(report["engineering_checks"] and report["legacy_event_matches"]==12
            and report["neutral_all_array_matches"]==9 and report["motor_positive_controls"]==18
            and report["source_fingerprint"]==version["entry_pin"]==PINS["entry_01"]
            and version["check_pin"]==PINS["entry_check_01"] and version["verified"]
            and version["source_commit"]==inv["git_base"]==smoke["git_base"]==report["source_commit"]
            and version["raw_arrays"]==311 and version["changed_words"]==version["changed_leaves"]==0
            and version["path_windows"]==1800 and version["physical_clocks"]==18
            and version["contact_rows"]==36 and version["pending_cases"]==6, "version reconciliation")
    return inv,smoke,tests,report,version,counts


def side_evidence():
    clock=read("fixed_clock_check_01")
    prior=read("route_grid_check_01")
    compare=read("fixed_clock_compare_01")
    graphic=read("fixed_clock_vector_02")
    require(clock["verification_passed"] and prior["verification_passed"] and compare["verified"]
            and graphic["accepted"] and graphic["minimum_gap_pt"]>0 and compare["cell_rows"]==16200
            and clock["settings"]==6 and clock["new_checks"]==8 and clock["reused"]==10
            and clock["historical_euler_sham_controls"]==2 and not clock["numerical_convergence"]
            and clock["both_support"]=={"direct":39,"mf":43}, "clock controls")
    for key,pattern in prior["patterns"].items():
        require(pattern==clock["patterns"][key],"direction changed")
    for key,n in {"direct_pattern":2,"mf_fixed_pattern":6,"mf_across_pattern":4,
                  "mf_both_neural":4,"mf_both_fixed100":4}.items():
        require(clock["patterns"][key]["n_supported"]==n and
                clock["patterns"][key]["stable"]==(n==6), "direction")
    return dict(label="Synthetic active-minus-sham comparisons, separate from the four-state exchange",
        seed=20261219,mode="MP",settings=6,original_archives=18,additional_archives=8,
        reused=10,legacy_sham_events_only=2,external_event_bin_us=100,stop_ms=2180,
        start_ms=[2000,2120.5],spike_intervals="(start,stop]",contact_intervals="[start,stop)",
        original_clock=prior["patterns"],fixed_clock=clock["patterns"],
        common_gids_across_both_clocks=clock["both_support"],
        changed_event_lists=clock["changed_out_of_eight"],biological_validation=False,
        numerical_convergence=False,causal_identification=False,pressure_calibrated=False,
        evidence=refs("fixed_route_clock_protocol.md","fixed_clock_01/receipt.json",
            "route_grid_check_01/patterns.csv","fixed_clock_check_01/receipt.json",
            "fixed_clock_check_01/event_changes.csv","fixed_clock_check_01/lat_gids.json",
            "fixed_clock_check_01/clock_contrasts.csv","fixed_clock_check_01/patterns.csv",
            "fixed_clock_peer/REPORT_zh.md","fixed_clock_peer/SHA256SUMS",
            "fixed_clock_compare_01/receipt.json","fixed_clock_compare_01/split.csv",
            "fixed_clock_compare_01/omit_one.csv","fixed_clock_figure_02/clock.pdf",
            "fixed_clock_vector_02/receipt.json","logs/fixed_clock_vector_01.txt"))


def intake():
    ledger=read("acquisition_readback_01")
    long=read("long_train_01")
    scalar=read("scalar_check_01")
    joint=read("joint_check_01")
    charge=read("charge_check_01")
    require(ledger["passed"] and not ledger["acquisition_verified"] and not ledger["ledger_reopened"]
            and ledger["animal_observations"]==0 and long["passed"] and long["retries_rejected"]
            and long["failed_splits"]==13 and not long["independent_data"]
            and scalar["passed"] and not scalar["independent_source_verified"]
            and joint["held_row_dependency_possible"] and not joint["predictor_execution_attested"]
            and charge["passed"] and charge["retained_old_failures"]==2, "intake scope")
    return dict(label="Synthetic engineering fixtures, independent of the MP simulations",
        raw_replay_charge_checks=charge["matched_pairs"],failed_charges_retained=charge["retained_old_failures"],
        acquisition_verified=False,ledger_reopened=False,real_animal_observations=0,
        split_score_checks=ledger["verified_scores"],long_train_comparisons=long["comparisons"],
        failed_disclosures_checked=long["failed_splits"],joint_input_rows_can_interact=True,
        scalar_predictions_checked=scalar["raw_predictions"],real_prediction_validated=False,
        evidence=refs("charge_check_01/receipt.json","registration_01/receipt.json","native_01/receipt.json",
            "delivery_check_01/receipt.json","joint_check_01/receipt.json","scalar_check_01/receipt.json",
            "acquisition_grid_01/receipt.json","acquisition_peer_02/receipt.json","acquisition_readback_01/receipt.json",
            "dossier_control_01/receipt.json","long_train_01/receipt.json","clamp_check_01/receipt.json"))


def contrast_audit():
    old=read("interaction_review_01")
    chart=old["cell_reference"]
    diagnostic=HERE/"logs/interaction_pair_01.txt"
    require(not old["general_sign_safety"] and not old["corrected_underlying_source"] and
            old["sign_or_value_failures"]==old["joint_flags_changed"]==0 and chart["rows"]==60 and
            chart["chart_sign_changes"]==chart["joint_sign_changes"]==chart["displayed_sign_changes"]==0
            and hash_file(diagnostic)=="3b5785e117350d461b78b9f10e0bf0d26e8a802987c326332ce572b632b5fe57",
            "four-state sign review")
    return dict(archived_sign_differences=old["sign_or_value_failures"],
        archived_threshold_flags_changed=old["joint_flags_changed"],cells_figure=chart,
        general_sign_safety=False,two_cell_null_false_reversal=True,endpoint_fix_in_snapshot=False,
        scope="Archived means and plotted points only. The sequential sum can report a false sign on an exact null.",
        evidence=refs("interaction_review_protocol.md","interaction_review_01/receipt.json",
                      "interaction_review_01/chart.csv","logs/interaction_pair_01.txt"))


def assemble(out):
    old_inv,old_smoke,swap,_=check_previous()
    inv,smoke,tests,report,version,counts=check_inputs()
    require(version["prior_commit"]==old_inv["git_base"]==old_smoke["git_base"] and
            inv["contract"]==old_inv["contract"] and inv["populations"]==old_inv["populations"]
            and inv["pathways"]==old_inv["pathways"] and old_inv["pathway_activity"]["comparisons"]==1800,
            "incorrect activity reuse")
    require(swap["all_conditions_sham"] and not swap["acoustic_stimulation"]
            and not swap["signed_mechanism_inference_allowed"] and not swap["numerical_convergence_certified"]
            and swap["topology_sha256"]==inv["contract"]["topology_sha256"]
            and swap["version_controls"]["complete_four_state_retest"] is False
            and not old_smoke["previous_ports"]["original_port_audit_passed"],"history")
    previous.sources(swap,current=False)
    env=context(__file__,previous.__file__,audit.__file__,regression.__file__,Path(require.__code__.co_filename),
            HERE/"maintenance_protocol.md",HERE/"figure_index.md",HISTORY/"SHA256SUMS",PRIOR/"sha256.json",
            *(HERE/name/"sha256.json" for name in PINS))
    meta=dict(cycle=13,assembly_base=env["git_base"],prior_aliases=ref(HISTORY/"SHA256SUMS"),
              evidence_label="engineering",biological_validation=False,prior_occupancy=old_inv["maintenance"]["origin_and_counts"],
              current_version_comparison=ref(HERE/"entry_compare_01/receipt.json"),
              figures=ref(HERE/"figure_index.md"),protocol=ref(HERE/"maintenance_protocol.md"))
    common=dict(maintenance=meta)
    save(out/NAMES[0],dict(inv,**common,archived_original=ref(HERE/"entry_01"/NAMES[0]),
        address_count_scope=old_inv["address_count_scope"],delivery_scope=old_inv["delivery_scope"],
        source_table=old_inv["source_table"],pathway_activity=old_inv["pathway_activity"],
        activity_scope="Cycle 12 activity reused after exact entry and pathway matches. Long runs remain historical.",
        supporting=refs("history/backend_inventory.json","entry_01/backend.npz","entry_check_01/receipt.json",
            "entry_check_01/pathways.csv","entry_check_01/arrivals.csv","entry_compare_01/raw.csv",
            "io_cross_01/receipt.json","mf_grid_check_01/receipt.json","flow_check_01/receipt.json")+
            previous.refs("inventory_01/pathways.csv","inventory_01/populations.csv","inventory_01/windows.csv",
                          "path_01/paths.csv","path_01/receipt.json")))
    save(out/NAMES[1],dict(smoke,**common,independent_check=True,passed=True,
        archived_original=ref(HERE/"entry_01"/NAMES[1]),observed_source="engineering",
        previous_ports=old_smoke["previous_ports"],independent_scope=old_smoke["independent_scope"],
        version_comparison=version,cross_check={k:report[k] for k in old_smoke["cross_check"]},
        data_interfaces=intake(),supporting=refs("entry_01/sha256.json","entry_check_01/receipt.json",
            "entry_check_01/checked.csv","entry_check_01/motor.csv","entry_compare_01/clocks.csv",
            "entry_compare_01/flow.csv","history/smoke_receipts.json","route_check_01/receipt.json",
            "figures_02/entry/entry.pdf","figures_02/routes/routes.pdf","vector_01/receipt.json")))
    save(out/NAMES[2],dict(swap,**common,previous_entry=ref(HISTORY/NAMES[2]),
        current_version_reruns=0,active_route_controls=side_evidence(),contrast_audit=contrast_audit(),
        support_figure=refs("figures_01/support/support.pdf","figures_01/support/interactions.csv",
                            "figures_01/support/support.csv","vector_01/receipt.json")))
    save(out/NAMES[3],dict(tests,**common,original=ref(HERE/"regression_01"/NAMES[3]),
              transcript=ref(HERE/"regression_01/pytest.txt"),previous_entry=ref(HISTORY/NAMES[3])))
    save(out/"receipt.json",dict(env,entry_files=list(NAMES),input_files=counts,engineering_only=True,
         original_reports_changed=False,source_aliases_written=False))
    index(out)
    print("entries",len(NAMES),"verified inputs",len(counts),"arrays",version["raw_arrays"],tests["summary"])
    print("existing all-sham exchange",swap["original_model_commit"],"no current reruns")
    print("historical directions and MF release",tests["historical_signed_inhibitory_gate_passed"],
          old_smoke["previous_ports"]["original_port_audit_passed"])


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--output",required=True,type=Path)
    assemble(fresh(cli.parse_args().output))
