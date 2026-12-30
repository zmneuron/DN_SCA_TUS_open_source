from types import SimpleNamespace

import numpy as np
import pytest

from dn_sca_tus.full_network import (
    AcousticExposure,
    FullNetworkRunner,
    build_canonical_conductance_binding,
)
from dn_sca_tus.stimulation.state_bank import MechanismStateBank


def _runtime_plan(n_ticks=2, dt_ms=0.1):
    times = np.arange(n_ticks, dtype="<f8") * dt_ms
    def waveform(scale):
        return SimpleNamespace(
            times_ms=times.copy(),
            g_fast_ns=np.full(n_ticks, scale, dtype="<f8"),
            g_k_us_ns=np.full(n_ticks, scale / 2.0, dtype="<f8"),
            g_gaba_tonic_ns=np.full(n_ticks, scale / 3.0, dtype="<f8"),
        )
    return SimpleNamespace(
        dt_ms=dt_ms,
        metadata={
            "effective_reversals_by_cell_type": {
                cell: {"E_fast": 0.0, "E_K_US": -90.0, "E_GABA_tonic": -70.0}
                for cell in (
                    "dn_excitatory_glutamatergic",
                    "dn_inhibitory_local",
                    "dn_inhibitory_nucleo_olivary",
                )
            }
        },
        waveforms={
            "dn_excitatory_glutamatergic": waveform(0.10),
            "dn_inhibitory_local": waveform(0.20),
            "dn_inhibitory_nucleo_olivary": waveform(0.30),
        },
    )


def test_ready_binding_expands_to_registered_gid_packet():
    binding = build_canonical_conductance_binding(_runtime_plan())
    packet = __import__(
        "dn_sca_tus.full_network.mechanistic_backend_adapter",
        fromlist=["expand_binding_to_network_packet"],
    ).expand_binding_to_network_packet(
        binding,
        population_gids={
            "Lat_E_L": np.asarray([0, 1], dtype="<i4"),
            "Lat_I_local_L": np.asarray([2], dtype="<i4"),
            "Lat_I_NO_L": np.asarray([3], dtype="<i4"),
        },
        dt_ms=0.1,
        n_ticks=2,
    )
    assert packet.target_gids.tolist() == [0, 1, 2, 3]
    assert packet.g_fast_ns.shape == (4, 2)
    assert packet.g_fast_ns[0].tolist() == [0.1, 0.1]
    assert packet.g_fast_ns[2].tolist() == [0.2, 0.2]
    assert packet.receipt()["native_backend_call_chain"].endswith("NeuralCircuit.advance_conductance")


def test_runner_uses_native_conductance_call_chain_and_records_receipt():
    manifest = __import__("dn_sca_tus.full_network", fromlist=["build_default_manifest"]).build_default_manifest()
    binding = build_canonical_conductance_binding(_runtime_plan())
    runner = FullNetworkRunner(manifest, seed=7, dt_ms=0.1, exchange_ms=0.1)
    exposure = AcousticExposure(
        "direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L", stop_ms=0.2
    )
    receipt = runner.run(
        "D_TUS", duration_ms=0.2, exposure=exposure,
        tus_route_override="direct_lcn", conductance_binding=binding,
        mechanism_opt_in=True,
    )
    delivery = receipt.mechanistic_conductance_delivery
    assert delivery is not None
    assert delivery["backend_call_verified"] is True
    assert delivery["all_ticks_delivered"] is True
    assert delivery["calls"] == 2
    assert delivery["target_gid_count"] == 374
    assert receipt.tus_signed_current_pa == {}


def test_runner_rejects_manual_conductance_binding_without_opt_in():
    manifest = __import__("dn_sca_tus.full_network", fromlist=["build_default_manifest"]).build_default_manifest()
    binding = build_canonical_conductance_binding(_runtime_plan())
    runner = FullNetworkRunner(manifest, seed=7, dt_ms=0.1, exchange_ms=0.1)
    exposure = AcousticExposure(
        "direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L", stop_ms=0.2
    )
    with pytest.raises(ValueError, match="manual hypothesis-only bindings"):
        runner.run(
            "D_TUS", duration_ms=0.2, exposure=exposure,
            tus_route_override="direct_lcn", conductance_binding=binding,
        )


def test_runner_rejects_conductance_binding_mixed_with_signed_current():
    manifest = __import__("dn_sca_tus.full_network", fromlist=["build_default_manifest"]).build_default_manifest()
    binding = build_canonical_conductance_binding(_runtime_plan())
    runner = FullNetworkRunner(manifest, seed=7, dt_ms=0.1, exchange_ms=0.1)
    exposure = AcousticExposure(
        "direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L", stop_ms=0.2
    )
    with pytest.raises(ValueError, match="cannot be combined"):
        runner.run(
            "D_TUS", duration_ms=0.2, exposure=exposure,
            tus_route_override="direct_lcn", conductance_binding=binding,
            mechanism_opt_in=True,
            tus_signed_current_pa={"Lat_E_L": 1.0},
            tus_current_evidence_label="synthetic",
        )


def test_runner_requires_explicit_mechanism_protocol_opt_in():
    manifest = __import__("dn_sca_tus.full_network", fromlist=["build_default_manifest"]).build_default_manifest()
    runner = FullNetworkRunner(manifest, seed=7, dt_ms=0.1, exchange_ms=0.1)
    exposure = AcousticExposure(
        "direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L", stop_ms=0.2
    )
    with pytest.raises(ValueError, match="mechanism_opt_in"):
        runner.run(
            "D_TUS", duration_ms=0.2, exposure=exposure,
            tus_route_override="direct_lcn",
            mechanism_protocol_source="unused-protocol.json",
        )


def test_runner_records_explicit_protocol_orchestration(monkeypatch):
    import dn_sca_tus.full_network.runner as runner_module

    manifest = __import__("dn_sca_tus.full_network", fromlist=["build_default_manifest"]).build_default_manifest()
    binding = build_canonical_conductance_binding(_runtime_plan(n_ticks=2, dt_ms=0.1))
    fake_plan = SimpleNamespace(sensory_rate_hz=np.zeros(2, dtype="<f8"))
    monkeypatch.setattr(
        runner_module,
        "build_canonical_mechanistic_binding",
        lambda *args, **kwargs: (
            fake_plan,
            binding,
            {"schema": "canonical-mechanistic-orchestration/1", "clock_identity_verified": True},
        ),
    )
    runner = FullNetworkRunner(manifest, seed=7, dt_ms=0.1, exchange_ms=0.1)
    exposure = AcousticExposure(
        "direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L", stop_ms=0.2
    )
    receipt = runner.run(
        "D_TUS", duration_ms=0.2, exposure=exposure,
        tus_route_override="direct_lcn", mechanism_protocol_source="protocol.json",
        mechanism_opt_in=True,
    )
    assert receipt.mechanistic_conductance_delivery is not None
    assert receipt.mechanistic_conductance_delivery["orchestration"]["clock_identity_verified"] is True


def test_runner_rejects_orchestrated_sensory_trace_until_transport_exists(monkeypatch):
    import dn_sca_tus.full_network.runner as runner_module

    manifest = __import__("dn_sca_tus.full_network", fromlist=["build_default_manifest"]).build_default_manifest()
    binding = build_canonical_conductance_binding(_runtime_plan(n_ticks=2, dt_ms=0.1))
    fake_plan = SimpleNamespace(sensory_rate_hz=np.asarray([1.0, 1.0], dtype="<f8"))
    monkeypatch.setattr(
        runner_module,
        "build_canonical_mechanistic_binding",
        lambda *args, **kwargs: (fake_plan, binding, {"schema": "canonical-mechanistic-orchestration/1"}),
    )
    runner = FullNetworkRunner(manifest, seed=7, dt_ms=0.1, exchange_ms=0.1)
    exposure = AcousticExposure(
        "sensory_auditory", 500.0, 480.0, 1000.0, 0.5, "MF_L", stop_ms=0.2
    )
    with pytest.raises(ValueError, match="no sensory-rate transport"):
        runner.run(
            "D_TUS", duration_ms=0.2, exposure=exposure,
            tus_route_override="sensory_auditory",
            mechanism_protocol_source="protocol.json", mechanism_opt_in=True,
        )


def test_runner_receipt_records_optional_per_gid_state_registry():
    manifest = __import__("dn_sca_tus.full_network", fromlist=["build_default_manifest"]).build_default_manifest()
    binding = build_canonical_conductance_binding(_runtime_plan())
    runner = FullNetworkRunner(manifest, seed=7, dt_ms=0.1, exchange_ms=0.1)
    exposure = AcousticExposure(
        "direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L", stop_ms=0.2
    )
    receipt = runner.run(
        "D_TUS", duration_ms=0.2, exposure=exposure,
        tus_route_override="direct_lcn", conductance_binding=binding,
        mechanism_opt_in=True,
        mechanism_state_bank=MechanismStateBank(),
        mechanism_state_run_id="runner-stateful-1",
    )
    delivery = receipt.mechanistic_conductance_delivery
    assert delivery is not None
    assert delivery["per_neuron_state_registry"] == "connected"
    assert delivery["state_registry"]["state_count"] == 3 * 374
