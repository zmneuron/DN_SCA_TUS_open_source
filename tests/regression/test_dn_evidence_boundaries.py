import json
from pathlib import Path

from dn_sca_tus.paths import package_root


def _load(name: str):
    return json.loads((package_root() / "assets" / "reference" / name).read_text(encoding="utf-8"))


def test_dn30_proxy_does_not_upgrade_real_mechanism():
    dn30 = _load("dn30_full_gate_summary.json")
    dn31 = _load("dn31_mechanism_gate_summary.json")
    assert int(dn30.get("full_gate_accepted_count", 0)) > 0
    assert int(dn31["mechanism_calibrated_accepted_count"]) == 0


def test_dn56_to_dn59_remain_fail_closed_without_real_input():
    for name in (
        "dn56_rerun_protocol_summary.json",
        "dn57_trajectory_scorer_summary.json",
        "dn58_trajectory_contract_summary.json",
        "dn59_adapter_summary.json",
    ):
        payload = _load(name)
        assert int(payload["mechanism_calibrated_accepted_count"]) == 0
        assert payload["network_rerun_invoked"] is False

