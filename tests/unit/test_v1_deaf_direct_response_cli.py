import json

from dn_sca_tus.cli import main


def test_v1_deaf_direct_response_cli(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-v1-deaf-direct-response",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "auditory_isolated_direct_V1_and_bidirectional_network_trends_without_DN_or_somatosensory_control"
    assert payload["gates"]["auditory_confound_excluded_for_reported_V1_design"] is True
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert (tmp_path / "v1_deaf_direct_response_evidence.json").is_file()
