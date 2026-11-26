from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
LEGACY_RUNTIME = ROOT / "legacy_runtime"
if str(LEGACY_RUNTIME) not in sys.path:
    sys.path.insert(0, str(LEGACY_RUNTIME))

import run_batch_tus as runtime
from tus_mechanisms import (
    assert_target_consistency,
    build_tus_model_spec,
    normalize_tus_mode,
    resolve_effective_targets,
)
from dn_sca_tus.stimulation.mechanistic_runtime import build_mechanistic_runtime_plan
from dn_sca_tus.acoustics.schema import AcousticField
from dn_sca_tus.stimulation.mechanistic import load_mechanistic_protocol


PROTOCOL = ROOT / "assets/protocols/dn_tus/mechanistic/enhancement_direct_gain.json"
DN_GIDS = {
    "dn_excitatory_glutamatergic": [1, 2],
    "dn_inhibitory_local": [3],
    "dn_inhibitory_nucleo_olivary": [4],
    "mossy_fibers": [5, 6],
}


class FakeNode:
    def __init__(self, model: str):
        self.model = model
        self.status = {}

    def set(self, values):
        self.status.update(values)


class FakeNest:
    def __init__(self):
        self.created = []
        self.connections = []
        self.neuron_status = {}

    def GetKernelStatus(self, key=None):
        if key == "resolution":
            return 0.1
        return {"resolution": 0.1}

    def Create(self, model):
        node = FakeNode(model)
        self.created.append(node)
        return node

    def NodeCollection(self, gids):
        owner = self
        class Collection(tuple):
            def set(self, values):
                for gid in self:
                    owner.neuron_status.setdefault(gid, {}).update(values)
            def get(self, key):
                return [owner.neuron_status[gid][key] for gid in self]
        return Collection(gids)

    def Connect(self, source, target, syn_spec=None):
        self.connections.append((source, tuple(target), syn_spec))


def test_mechanistic_modes_and_target_contracts():
    for mode in ("direct_only", "sensory_only", "combined", "all_off"):
        assert normalize_tus_mode("dn_mechanistic_conductance", mode) == mode
        spec = build_tus_model_spec("dn_mechanistic_conductance", mode)
        assert spec.receptor_name == "G_FAST/G_K_US/G_GABA_TONIC"
        targets = resolve_effective_targets(spec.tus_model, mode, None)
        if mode in {"direct_only", "combined"}:
            assert set(targets) == set(runtime.MECHANISTIC_DN_CELL_TYPES)
            counts = assert_target_consistency(spec.tus_model, mode, {targets[0]: [1]})
            assert counts["dn"] == 1
        else:
            assert targets == []
            assert_target_consistency(spec.tus_model, mode, {})


def test_protocol_path_accepts_runner_key_first():
    assert runtime._mechanistic_protocol_path(
        {
            "dn_tus_protocol_path": "runner.json",
            "mechanistic_protocol_path": "legacy.json",
        }
    ) == "runner.json"


def test_mechanistic_runtime_rejects_canonical_scaffold_and_accepts_run_copy(tmp_path):
    try:
        runtime.validate_mechanistic_runtime_scaffold_path(
            runtime.DEFAULT_NORMAL_V2_CANONICAL_SCAFFOLD
        )
    except RuntimeError as exc:
        assert "canonical scaffold" in str(exc)
    else:
        raise AssertionError("canonical scaffold must be rejected")

    run_copy = tmp_path / "run-id" / "data" / "input_scaffold.hdf5"
    run_copy.parent.mkdir(parents=True)
    run_copy.write_bytes(b"run-local-copy")
    assert runtime.validate_mechanistic_runtime_scaffold_path(run_copy) == run_copy.resolve()


def test_canonical_hash_guard_detects_mutation(tmp_path):
    canonical = tmp_path / "canonical.hdf5"
    canonical.write_bytes(b"frozen")
    expected = runtime._safe_sha256_file(str(canonical))
    assert runtime.verify_canonical_scaffold_hash(canonical, expected) == expected
    canonical.write_bytes(b"mutated")
    try:
        runtime.verify_canonical_scaffold_hash(canonical, expected)
    except RuntimeError as exc:
        assert "changed during mechanistic runtime" in str(exc)
    else:
        raise AssertionError("canonical mutation must be detected")


def test_only_three_dn_models_switch_before_prepare():
    cell_models = {
        cell_type: SimpleNamespace(model="eglif_cond_alpha_multisyn_ca")
        for cell_type in runtime.MECHANISTIC_DN_CELL_TYPES
    }
    cell_models["purkinje_cell"] = SimpleNamespace(model="eglif_cond_alpha_multisyn_ca")
    sim_config = SimpleNamespace(cell_models=cell_models)

    previous = runtime.configure_mechanistic_dn_models(sim_config)

    assert set(previous) == set(runtime.MECHANISTIC_DN_CELL_TYPES)
    for cell_type in runtime.MECHANISTIC_DN_CELL_TYPES:
        assert cell_models[cell_type].model == runtime.MECHANISTIC_NEST_MODEL
    assert cell_models["purkinje_cell"].model == "eglif_cond_alpha_multisyn_ca"


def _inject(mode: str):
    nest = FakeNest()
    plan = build_mechanistic_runtime_plan(PROTOCOL, mode=mode)
    result = runtime.inject_mechanistic_tus(
        nest,
        DN_GIDS,
        mode=mode,
        config={},
        runtime_plan=plan,
    )
    return nest, result


def _spatial_field(pc_pressure_kpa: float = 10.0):
    protocol = load_mechanistic_protocol(PROTOCOL, evidence_mode="hypothesis-only")
    pressure = np.full((3, 3, 3), 100.0, dtype=float)
    pressure[2, :, :] = pc_pressure_kpa
    return AcousticField(
        pressure_peak_kpa=pressure,
        origin_xyz=np.asarray([0.0, 0.0, 0.0]),
        spacing_xyz=np.asarray([1.0, 1.0, 1.0]),
        coordinate_unit="um",
        coordinate_system="test",
        axis_order="xyz",
        carrier_freq_hz=500000.0,
        scaffold_to_field_affine=np.eye(4),
        evidence_level="hypothesis_only",
        source_sha256=protocol.acoustic_field_asset.sha256,
        metadata={
            "simulation_kind": "deterministic_fixture",
            "exposure_reference": {
                "pressure_role": "source_peak_pressure_kpa",
                "source_pressure_kpa": protocol.stimulation.pressure_peak_kpa,
                "source_definition": "synthetic unit-test source",
            },
            "temperature_rise_c": 0.0,
            "mechanical_index": 0.1,
            "isppa_w_cm2": 1.0,
            "ispta_w_cm2": 0.1,
        },
    )


def _spatial_positions():
    return {
        "dn_excitatory_glutamatergic": np.asarray([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]),
        "dn_inhibitory_local": np.asarray([[0.0, 1.0, 0.0]]),
        "dn_inhibitory_nucleo_olivary": np.asarray([[1.0, 1.0, 0.0]]),
        "purkinje_cell": np.asarray([[2.0, 0.0, 0.0]]),
    }


def test_direct_only_uses_conductance_ports_and_never_port_zero():
    nest, (_, stimulated, _, sensory_source, metadata) = _inject("direct_only")

    receptor_types = [
        connection[2]["receptor_type"]
        for connection in nest.connections
        if connection[2] is not None
    ]
    assert receptor_types
    assert set(receptor_types).issubset({1, 2, 3})
    assert 0 not in receptor_types
    assert sensory_source is None
    assert set(stimulated) == set(runtime.MECHANISTIC_DN_CELL_TYPES)
    assert metadata["i_stim_port_used"] is False
    assert all(node.model == "step_current_generator" for node in nest.created)


def test_sensory_only_routes_poisson_source_to_mossy_fibers():
    nest, (_, stimulated, transports, sensory_source, metadata) = _inject("sensory_only")

    assert stimulated == {}
    assert transports == {}
    assert sensory_source is not None
    assert sensory_source.model == "inhomogeneous_poisson_generator"
    assert metadata["sensory_target"] == "mossy_fibers"
    assert any(
        source is sensory_source and targets == tuple(DN_GIDS["mossy_fibers"]) and syn_spec is None
        for source, targets, syn_spec in nest.connections
    )
    assert all(connection[2] is None for connection in nest.connections)


def test_spatial_runtime_samples_same_field_and_records_targeting_gate():
    nest = FakeNest()
    gids = {**DN_GIDS, "purkinje_cell": [7]}
    _, stimulated, transports, _, metadata = runtime.inject_mechanistic_tus(
        nest,
        gids,
        mode="direct_only",
        config={
            "dn_tus_protocol_path": str(PROTOCOL),
            "mechanistic_evidence_mode": "hypothesis-only",
            "dn_tus_evidence_mode": "hypothesis_only",
            "mechanistic_pressure_bin_width_kpa": 5.0,
        },
        placement_positions_by_type=_spatial_positions(),
        acoustic_field=_spatial_field(),
    )
    assert set(stimulated) == set(runtime.MECHANISTIC_DN_CELL_TYPES)
    assert transports
    assert metadata["targeting_summary"]["targeting_gate_pass"] is True
    assert metadata["targeting_summary"]["pc_p95_over_dn_p50"] <= 0.25
    assert metadata["pressure_summary_by_type"]["purkinje_cell"]["p95_kpa"] == 10.0


def test_formal_spatial_runtime_fails_closed_when_pc_exposure_is_high():
    nest = FakeNest()
    gids = {**DN_GIDS, "purkinje_cell": [7]}
    try:
        runtime.inject_mechanistic_tus(
            nest,
            gids,
            mode="direct_only",
            config={
                "dn_tus_protocol_path": str(PROTOCOL),
                "mechanistic_evidence_mode": "hypothesis-only",
                "dn_tus_evidence_mode": "formal",
            },
            placement_positions_by_type=_spatial_positions(),
            acoustic_field=_spatial_field(pc_pressure_kpa=200.0),
        )
    except RuntimeError as exc:
        assert "blocked_acoustic_targeting" in str(exc)
    else:
        raise AssertionError("formal runtime must reject high PC exposure")


def test_combined_and_all_off_keep_routes_independent():
    combined_nest, (_, combined_stimulated, _, combined_sensory, _) = _inject("combined")
    assert set(combined_stimulated) == set(runtime.MECHANISTIC_DN_CELL_TYPES)
    assert combined_sensory is not None
    assert any(connection[2] is not None for connection in combined_nest.connections)
    assert any(connection[2] is None for connection in combined_nest.connections)

    off_nest, (_, off_stimulated, off_transports, off_sensory, off_metadata) = _inject("all_off")
    assert off_stimulated == {}
    assert off_transports == {}
    assert off_sensory is None
    assert off_nest.created == []
    assert off_nest.connections == []
    assert off_metadata["sensory_source_model"] == "disabled"
