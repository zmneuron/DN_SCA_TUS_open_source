import json

from dn_sca_tus.cli import main


def test_lcn_author_data_request_cli_is_fail_closed(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-lcn-author-data-request",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "joint_lcn_mep_eeg_request_package_ready_but_not_sent_and_no_raw_data_received"
    assert payload["gates"]["request_sent"] is False
    assert payload["gates"]["raw_mep_received"] is False
    assert payload["gates"]["raw_eeg_received"] is False
    assert payload["gates"]["reusable_license_verified"] is False
    assert payload["gates"]["direct_DN_subtype_response_available"] is False
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert (tmp_path / "lcn_author_data_request_evidence.json").is_file()
