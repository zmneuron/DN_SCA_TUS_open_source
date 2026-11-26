import json

from dn_sca_tus.cli import main


def test_cerebellar_figure_trend_cli(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-cerebellar-figure-trends",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "official_figure_level_remote_network_and_seizure_trends_only"
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert (tmp_path / "cerebellar_figure_trend_evidence.json").is_file()
