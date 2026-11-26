from pathlib import Path

import yaml

from dn_sca_tus.analysis.core import simulation_h5_files
from dn_sca_tus.benchmark.metrics import interval_loss, population_metrics, spike_train_metrics
from dn_sca_tus.cli import build_parser
from dn_sca_tus.paths import package_root


def test_interval_loss_is_zero_inside_and_monotonic_outside():
    assert interval_loss(10.0, 7.0, 15.0) == 0.0
    assert interval_loss(5.0, 7.0, 15.0) < interval_loss(0.0, 7.0, 15.0)


def test_spike_metrics_and_silent_zero_fill():
    metrics = spike_train_metrics([100.0, 120.0, 140.0], start_ms=100.0, stop_ms=200.0)
    assert metrics["rate_hz"] == 30.0
    summary, rows = population_metrics(
        [100.0, 120.0, 140.0],
        [1, 1, 1],
        neuron_ids=[1],
        start_ms=100.0,
        stop_ms=200.0,
        total_neuron_count=2,
    )
    assert len(rows) == 1
    assert summary["population_mean_rate_hz"] == 15.0
    assert summary["silent_fraction"] == 0.5


def test_v2_config_counts_and_connection_responsibilities():
    config = yaml.safe_load((package_root() / "models/mainline/normal_v2.yaml").read_text(encoding="utf-8"))
    assert config["cell_types"]["dn_excitatory_glutamatergic"]["spatial"]["count"] == 225
    assert config["cell_types"]["dn_inhibitory_nucleo_olivary"]["spatial"]["count"] == 112
    assert config["cell_types"]["dn_inhibitory_local"]["spatial"]["count"] == 37
    connectivity = config["connectivity"]
    no_outputs = {
        name
        for name, value in connectivity.items()
        if "dn_inhibitory_nucleo_olivary" in value.get("presynaptic", {}).get("cell_types", [])
    }
    assert no_outputs == {"dn_inhibitory_nucleo_olivary_to_io"}
    assert "dn_inhibitory_local_to_excitatory" in connectivity
    assert "dn_inhibitory_local_to_local" in connectivity
    assert "dn_inhibitory_local_to_nucleo_olivary" in connectivity


def test_v2_cli_commands_parse(tmp_path: Path):
    parser = build_parser()
    benchmark = parser.parse_args(["benchmark", "normal-v2", "--protocol", "synapse", "--output-dir", str(tmp_path)])
    calibration = parser.parse_args(["calibrate", "normal-v2", "--stage", "intrinsic", "--output-dir", str(tmp_path)])
    loop = parser.parse_args(["benchmark", "normal-v2", "--protocol", "no-io-loop", "--output-dir", str(tmp_path)])
    assert benchmark.protocol == "synapse"
    assert calibration.stage == "intrinsic"
    assert loop.protocol == "no-io-loop"


def test_repeat_h5_files_replace_canonical_representative(tmp_path: Path):
    data_dir = tmp_path / "data"
    repeats_dir = data_dir / "repeats"
    repeats_dir.mkdir(parents=True)
    (data_dir / "normal_v2.h5").touch()
    (repeats_dir / "normal_v2__run002.h5").touch()
    (repeats_dir / "normal_v2__run001.h5").touch()
    assert [path.name for path in simulation_h5_files(tmp_path)] == [
        "normal_v2__run001.h5",
        "normal_v2__run002.h5",
    ]
