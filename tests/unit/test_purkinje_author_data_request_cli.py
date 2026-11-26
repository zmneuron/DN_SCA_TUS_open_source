import json

from dn_sca_tus.cli import main


def test_purkinje_author_data_request_cli(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-purkinje-author-data-request",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == (
        "purkinje_author_request_package_ready_but_not_sent_and_no_raw_data_received"
    )
    assert payload["contact_audit"]["verified_email_count"] == 1
    assert payload["contact_audit"]["unverified_emails_were_not_inferred"] is True
    assert payload["gates"]["request_sent"] is False
    assert payload["gates"]["raw_files_received"] is False
    assert payload["gates"]["purkinje_classifier_training_allowed"] is False
    assert payload["gates"]["direct_DN_parameter_optimization_allowed"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
    assert (tmp_path / "purkinje_author_data_request_evidence.json").is_file()
