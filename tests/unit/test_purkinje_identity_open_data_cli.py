import json

from dn_sca_tus.cli import main


def test_purkinje_identity_open_data_cli(tmp_path, capsys):
    returncode = main(
        ["research", "audit-purkinje-identity-open-data", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == "no_open_adult_rat_purkinje_soma_layer_truth_morphology_prior_only"
    assert payload["upgrade_eligible_candidate_count"] == 0
    assert payload["gates"]["open_adult_rat_purkinje_morphology_prior_available"] is True
    assert payload["gates"]["purkinje_soma_layer_mask_available"] is False
    assert payload["gates"]["direct_DN_parameter_optimization_allowed"] is False
    assert (tmp_path / "purkinje_identity_open_data_audit.json").is_file()
    assert (tmp_path / "purkinje_identity_candidate_matrix.csv").is_file()
