import json
from pathlib import Path

from scripts.research.audit_full_network_timing import build_audit
from scripts.research.run_full_network_timing_analysis import CONTRACT, load_pc_dn_mapping, load_contract


ROOT = Path(__file__).resolve().parents[2]
SCAFFOLD = ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/runs/enhancement/all-off/20260728T162528Z-research-open_data_dn_tus_hypothesis_v1/data/input_scaffold.hdf5"


def test_frozen_scaffold_mapping_reconstructs_all_dn_e_indegrees():
    contract = load_contract()
    mapping = load_pc_dn_mapping(SCAFFOLD, contract)
    assert len(mapping) == 225
    assert {len(value) for value in mapping.values()} == {50}
    assert sum(len(value) for value in mapping.values()) == 11250
    assert len({pc for values in mapping.values() for pc in values}) == 360


def test_full_network_result_is_informative_but_signed_mechanism_fails():
    audit = build_audit()
    assert audit["status"] == "passed_event_locked_timing_but_signed_pc_dn_incompatible"
    assert audit["raw_gates"]["mapping_complete"] is True
    assert audit["raw_gates"]["event_informative"] is True
    assert audit["raw_gates"]["dynamic_timing"] is True
    assert audit["signed_pc_dn_gate"]["passed"] is False
    assert audit["model_decision"]["direct_dn_ultrasound_demonstrated"] is False
    assert audit["model_decision"]["parameter_retuning_allowed"] is False


def test_contract_remains_frozen_before_analysis():
    payload = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert payload["status"] == "frozen_before_analysis"
    assert payload["prohibitions"]
