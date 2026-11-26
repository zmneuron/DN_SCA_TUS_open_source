from pathlib import Path
from types import SimpleNamespace

import h5py

from dn_sca_tus.simulation.runner import _enable_spike_only_recording


def test_duration_extension_keeps_baseline_sources_active():
    from run_batch_tus import configure_simulation_duration

    simulation = SimpleNamespace(
        duration=1500.0,
        devices={
            "background": SimpleNamespace(stop=1500.0),
            "spikes": SimpleNamespace(),
        },
    )
    extended = configure_simulation_duration(simulation, 5000.0)
    assert simulation.duration == 5000.0
    assert simulation.devices["background"].stop == 5000.0
    assert extended == {"background": 5000.0}


def test_spike_only_prunes_only_multimeters(tmp_path: Path):
    source = Path("assets/scaffolds/dentate_nucleus_normal_v2.hdf5")
    target = tmp_path / "input_scaffold.hdf5"
    target.write_bytes(source.read_bytes())
    removed = _enable_spike_only_recording(target)
    assert removed > 0
    with h5py.File(target, "r") as handle:
        active = next(
            dataset
            for dataset in handle["files"].values()
            if "active_config" in str(dataset.attrs.get("meta", ""))
        )
        text = active[()].decode("utf-8")
        assert '"device":"multimeter"' not in text
        assert '"device":"spike_recorder"' in text
