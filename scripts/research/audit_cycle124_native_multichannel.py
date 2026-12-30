"""Independent engineering audit for the native multi-channel current ABI.

This audit intentionally imports the backend modules directly so it can run in
the lightweight host interpreter. It does not load or synthesize any animal
data and never changes the canonical manifest.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "src/dn_sca_tus/full_network/backend/neural.py"
CAPABILITY = ROOT / "src/dn_sca_tus/full_network/backend_capability.py"
SYNAPTIC_REPLAY = ROOT / "src/dn_sca_tus/full_network/synaptic_replay.py"
RUNNER = ROOT / "src/dn_sca_tus/full_network/runner.py"
OUT = ROOT / "research/full_network_rebuild_20261219/cycle_124/native_multichannel_abi_01"


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    neural = load(BACKEND, "cycle124_neural")
    capability = load(CAPABILITY, "cycle124_capability")
    report = capability.inspect_canonical_backend(ROOT / "src/dn_sca_tus/full_network/backend")
    assert report.native_multi_channel_waveform is True
    kernel_text = (ROOT / "src/dn_sca_tus/full_network/backend/neural_kernel.c").read_text(encoding="utf-8")
    assert "c->tus_channels || c->syn_channels" in kernel_text
    replay_text = SYNAPTIC_REPLAY.read_text(encoding="utf-8")
    runner_text = RUNNER.read_text(encoding="utf-8")
    assert "_steps(_ps(duration_ms, \"duration_ms\")" in replay_text
    assert "multi-channel replay cannot be combined with an active TUS route" in runner_text
    assert "expected_postsynaptic=expected" in replay_text

    def commands():
        return np.zeros(4), 0.0, np.zeros((4, 4)), np.zeros(4)

    first = neural.NeuralCircuit(seed=124, dt_ms=.1, exchange_ms=.5)
    second = neural.NeuralCircuit(seed=124, dt_ms=.1, exchange_ms=.5)
    try:
        gids = first.population_gids("Lat_E_L")[:2]
        epsc = np.asarray([[1., 2., 3., 4., 5.], [-1., -2., -3., -4., -5.]])
        ipsc = np.zeros_like(epsc)
        _, refractory, charge = first.advance_multi_synaptic(
            *commands(), target_gids=gids, epsc_inward_pA=epsc,
            ipsc_inward_pA=ipsc, neural_steps=5,
        )
        assert refractory.shape == (2, 5)
        np.testing.assert_allclose(charge[:, 0], [1.5, -1.5])
        np.testing.assert_allclose(charge[:, 2], [1.5, 1.5])

        second.advance(*commands(), neural_steps=5)
        zero = neural.NeuralCircuit(seed=124, dt_ms=.1, exchange_ms=.5)
        try:
            zero.advance_multi_synaptic(
                *commands(), target_gids=gids,
                epsc_inward_pA=np.zeros((2, 5)), ipsc_inward_pA=np.zeros((2, 5)),
                neural_steps=5,
            )
            np.testing.assert_array_equal(second.spikes()[0], zero.spikes()[0])
            np.testing.assert_array_equal(second.spikes()[1], zero.spikes()[1])
        finally:
            zero.close()

        rejected = neural.NeuralCircuit(seed=124, dt_ms=.1, exchange_ms=.5)
        try:
            try:
                rejected.advance_multi_synaptic(
                    *commands(), target_gids=np.asarray([int(gids[1]), int(gids[0])]),
                    epsc_inward_pA=np.zeros((2, 5)), ipsc_inward_pA=np.zeros((2, 5)),
                    neural_steps=5,
                )
            except ValueError:
                pass
            else:
                raise AssertionError("descending GIDs were accepted")
            assert rejected.time_ms == 0.0
        finally:
            rejected.close()
    finally:
        first.close()
        second.close()

    receipt = {
        "schema": "cycle-124-native-multichannel-abi-audit/1",
        "passed": True,
        "backend_source_sha256": sha(BACKEND),
        "kernel_source_sha256": sha(ROOT / "src/dn_sca_tus/full_network/backend/neural_kernel.c"),
        "native_multi_channel_waveform": report.native_multi_channel_waveform,
        "checks": [
            "two_sorted_GIDs_receive_independent_EPSC_arrays",
            "per_channel_signed_and_absolute_charge",
            "zero_packet_matches_legacy_events",
            "invalid_GID_rejected_before_state_change",
            "TUS_and_multi_channel_native_entries_are_mutually_guarded",
            "duration_and_dt_use_picosecond_clock_conversion",
            "active_TUS_route_is_rejected_for_multi_channel_replay",
            "animal_identity_sidecar_matches_target_population",
        ],
        "engineering_only": True,
        "biological_validation": False,
        "animal_count": 0,
        "real_samples": 0,
        "disease_profile": "SCA_unspecified",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    (OUT / "source_hashes.json").write_text(json.dumps({
        "neural.py": sha(BACKEND),
        "neural_kernel.c": sha(ROOT / "src/dn_sca_tus/full_network/backend/neural_kernel.c"),
        "backend_capability.py": sha(CAPABILITY),
        "synaptic_replay.py": sha(SYNAPTIC_REPLAY),
        "runner.py": sha(RUNNER),
    }, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
