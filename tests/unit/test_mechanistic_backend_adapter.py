from types import SimpleNamespace

import numpy as np
import pytest

import dn_sca_tus.full_network.mechanistic_backend_adapter as adapter
from dn_sca_tus.full_network.backend_capability import BackendCapabilityReport
from dn_sca_tus.stimulation.state_bank import MechanismStateBank


def _blocked_report() -> BackendCapabilityReport:
    return BackendCapabilityReport(
        backend_name="test",
        source_hashes={"test": "a" * 64},
        legacy_signed_current=True,
        graph_synaptic_conductance_events=True,
        continuous_external_conductance=False,
        receptor_ports=("EX",),
        membrane_state_slots=7,
        evidence_level="engineering_source_audit",
        blocked_reasons=("BACKEND_UNSUPPORTED_CONTINUOUS_TUS_CONDUCTANCE",),
    )


def _ready_report() -> BackendCapabilityReport:
    return BackendCapabilityReport(
        backend_name="test",
        source_hashes={"test": "b" * 64},
        legacy_signed_current=True,
        graph_synaptic_conductance_events=True,
        continuous_external_conductance=True,
        receptor_ports=("G_FAST", "G_K_US", "G_GABA_TONIC"),
        membrane_state_slots=7,
        evidence_level="engineering_source_audit",
        blocked_reasons=(),
    )


def _plan():
    times = np.asarray([0.0, 1.0, 2.0], dtype="<f8")
    waveform = SimpleNamespace(
        times_ms=times,
        g_fast_ns=np.asarray([0.0, 0.1, 0.0], dtype="<f8"),
        g_k_us_ns=np.asarray([0.0, 0.2, 0.0], dtype="<f8"),
        g_gaba_tonic_ns=np.asarray([0.0, 0.3, 0.0], dtype="<f8"),
    )
    return SimpleNamespace(
        dt_ms=1.0,
        metadata={
            "effective_reversals_by_cell_type": {
                "dn_excitatory_glutamatergic": {
                    "E_fast": 0.0, "E_K_US": -90.0, "E_GABA_tonic": -70.0,
                },
                "dn_inhibitory_local": {
                    "E_fast": 0.0, "E_K_US": -90.0, "E_GABA_tonic": -70.0,
                },
                "dn_inhibitory_nucleo_olivary": {
                    "E_fast": 0.0, "E_K_US": -90.0, "E_GABA_tonic": -70.0,
                },
            }
        },
        waveforms={
            "dn_excitatory_glutamatergic": waveform,
            "dn_inhibitory_local": SimpleNamespace(
                times_ms=times.copy(),
                g_fast_ns=np.asarray([0.0, 0.1, 0.0], dtype="<f8"),
                g_k_us_ns=np.asarray([0.0, 0.2, 0.0], dtype="<f8"),
                g_gaba_tonic_ns=np.asarray([0.0, 0.3, 0.0], dtype="<f8"),
            ),
            "dn_inhibitory_nucleo_olivary": SimpleNamespace(
                times_ms=times.copy(),
                g_fast_ns=np.asarray([0.0, 0.1, 0.0], dtype="<f8"),
                g_k_us_ns=np.asarray([0.0, 0.2, 0.0], dtype="<f8"),
                g_gaba_tonic_ns=np.asarray([0.0, 0.3, 0.0], dtype="<f8"),
            ),
        },
    )


def test_current_backend_returns_empty_blocked_binding(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _blocked_report())
    binding = adapter.build_canonical_conductance_binding(_plan())
    assert binding.status == "blocked_backend_capability"
    assert binding.packets == {}
    assert binding.receipt()["legacy_signed_current_fallback"] is False
    with pytest.raises(adapter.MechanisticBackendAdapterError, match="blocked"):
        binding.require_ready()


def test_current_backend_source_audit_exposes_transport_without_current_fallback():
    binding = adapter.build_canonical_conductance_binding(_plan())
    assert binding.ready
    receipt = binding.receipt()
    assert receipt["transport_is_membrane_current"] is False
    assert receipt["legacy_signed_current_fallback"] is False
    assert receipt["backend"]["continuous_external_conductance"] is True


def test_ready_binding_contains_conductance_only_packets(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _ready_report())
    binding = adapter.build_canonical_conductance_binding(_plan())
    assert binding.ready
    packet = binding.packets["dn_excitatory_glutamatergic"]
    assert packet.receipt()["transport_is_membrane_current"] is False
    assert packet.receipt()["reversal_potentials_mV"]["E_K_US"] == -90.0
    assert binding.receipt()["packet_count"] == 3


def test_ready_binding_preserves_source_status_and_evidence_metadata(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _ready_report())
    plan = _plan()
    plan.metadata["status"] = "blocked_hypothesis_only"
    plan.metadata["evidence_level"] = "hypothesis_only"
    binding = adapter.build_canonical_conductance_binding(plan)
    receipt = binding.receipt()
    assert receipt["source_status"] == "blocked_hypothesis_only"
    assert receipt["source_evidence_level"] == "hypothesis_only"
    packet = adapter.expand_binding_to_network_packet(
        binding,
        population_gids={
            "Lat_E_L": np.asarray([0], dtype="<i4"),
            "Lat_I_local_L": np.asarray([1], dtype="<i4"),
            "Lat_I_NO_L": np.asarray([2], dtype="<i4"),
        },
        dt_ms=1.0,
        n_ticks=3,
    )
    assert packet.receipt()["source_status"] == "blocked_hypothesis_only"
    assert packet.receipt()["source_evidence_level"] == "hypothesis_only"


def test_ready_binding_requires_reversal_potentials(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _ready_report())
    plan = _plan()
    plan.metadata = {}
    with pytest.raises(
        adapter.MechanisticBackendAdapterError,
        match="effective_reversals_by_cell_type|reversal potentials",
    ):
        adapter.build_canonical_conductance_binding(plan)


def test_negative_conductance_is_rejected(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _ready_report())
    plan = _plan()
    plan.waveforms["dn_excitatory_glutamatergic"].g_fast_ns[1] = -0.1
    with pytest.raises(adapter.MechanisticBackendAdapterError, match="non-negative"):
        adapter.build_canonical_conductance_binding(plan)


def test_ready_binding_rejects_unknown_cell_type(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _ready_report())
    plan = _plan()
    plan.waveforms.pop("dn_inhibitory_nucleo_olivary")
    plan.waveforms["unexpected_cell"] = plan.waveforms["dn_inhibitory_local"]
    with pytest.raises(adapter.MechanisticBackendAdapterError, match="exactly the three"):
        adapter.build_canonical_conductance_binding(plan)


def test_ready_binding_rejects_time_step_mismatch(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _ready_report())
    plan = _plan()
    plan.waveforms["dn_inhibitory_local"].times_ms[2] = 2.5
    with pytest.raises(adapter.MechanisticBackendAdapterError, match="time step"):
        adapter.build_canonical_conductance_binding(plan)


def test_continuous_backend_without_receptor_semantics_remains_blocked(monkeypatch):
    report = _ready_report()
    report = BackendCapabilityReport(
        **{**report.__dict__, "receptor_ports": ("EX", "IN", "SLOW")}
    )
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: report)
    binding = adapter.build_canonical_conductance_binding(_plan())
    assert binding.status == "blocked_backend_capability"
    assert binding.packets == {}
    assert any("RECEPTOR_SEMANTICS" in value for value in binding.blocked_reasons)


def test_per_gid_state_registry_is_connected_and_independent(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _ready_report())
    binding = adapter.build_canonical_conductance_binding(_plan())
    bank = MechanismStateBank()
    packet = adapter.expand_binding_to_network_packet(
        binding,
        population_gids={
            "Lat_E_L": np.asarray([0, 1], dtype="<i4"),
            "Lat_I_local_L": np.asarray([2], dtype="<i4"),
            "Lat_I_NO_L": np.asarray([3], dtype="<i4"),
        },
        dt_ms=1.0,
        n_ticks=3,
        state_bank=bank,
        run_id="stateful-run-1",
    )
    receipt = packet.receipt()
    assert receipt["mechanism_state_scope"] == "per_gid_stateful_transport_replay"
    assert receipt["per_neuron_state_registry"] == "connected"
    assert receipt["state_registry"]["state_count"] == 12
    assert len(bank) == 12
    bank.advance("stateful-run-1", "gid:0", "g_fast_exc", 0.9, 1.0)
    assert bank.get("stateful-run-1", "gid:0", "g_fast_exc").value == 0.9
    assert bank.get("stateful-run-1", "gid:1", "g_fast_exc").value == 0.0


def test_per_gid_state_registry_can_apply_declared_first_order_tau(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _ready_report())
    binding = adapter.build_canonical_conductance_binding(_plan())
    packet = adapter.expand_binding_to_network_packet(
        binding,
        population_gids={
            "Lat_E_L": np.asarray([0], dtype="<i4"),
            "Lat_I_local_L": np.asarray([1], dtype="<i4"),
            "Lat_I_NO_L": np.asarray([2], dtype="<i4"),
        },
        dt_ms=1.0,
        n_ticks=3,
        state_bank=MechanismStateBank(),
        run_id="stateful-run-2",
        state_tau_ms={
            "g_fast_exc": 2.0,
            "g_K_mech": 2.0,
            "g_GABA_tonic": 2.0,
        },
    )
    # The declared first-order state starts at zero and approaches the 0.1 nS
    # target through the exact held-target relaxation, proving that the packet
    # was produced through per-GID state without coarse-step Euler overshoot.
    assert packet.g_fast_ns[0].tolist() == pytest.approx(
        [0.0, 0.03934693402873666, 0.023865121854119112], abs=1e-12
    )
    assert packet.receipt()["state_registry"]["state_tau_ms"]["g_fast_exc"] == 2.0


def test_state_registry_requires_explicit_run_id(monkeypatch):
    monkeypatch.setattr(adapter, "inspect_canonical_backend", lambda source_dir=None: _ready_report())
    binding = adapter.build_canonical_conductance_binding(_plan())
    with pytest.raises(adapter.MechanisticBackendAdapterError, match="run_id is required"):
        adapter.expand_binding_to_network_packet(
            binding,
            population_gids={
                "Lat_E_L": np.asarray([0], dtype="<i4"),
                "Lat_I_local_L": np.asarray([1], dtype="<i4"),
                "Lat_I_NO_L": np.asarray([2], dtype="<i4"),
            },
            dt_ms=1.0,
            n_ticks=3,
            state_bank=MechanismStateBank(),
        )
