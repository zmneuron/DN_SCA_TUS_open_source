from __future__ import annotations

import json
from pathlib import Path

import pytest

from dn_sca_tus.benchmark.dn_tus_schema import CELL_TYPES
from dn_sca_tus.stimulation.mechanistic import (
    BiphasicAHPState,
    MechanisticStimulationError,
    MicrozoneGlialState,
    UltrasoundSensoryDrive,
    biphasic_AHP,
    load_mechanism_calibration,
    load_mechanistic_protocol,
    local_inhibitory_recruitment,
    resolve_stimulation_route,
    slow_tonic_gaba,
)


ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_DIR = ROOT / "assets/protocols/dn_tus/mechanistic"
CALIBRATION_DIR = ROOT / "assets/calibration/dn_tus/mechanistic"


@pytest.mark.parametrize(
    ("mode", "direct", "sensory"),
    [
        ("direct_only", True, False),
        ("sensory_only", False, True),
        ("combined", True, True),
        ("all_off", False, False),
    ],
)
def test_explicit_sensory_modes(mode: str, direct: bool, sensory: bool):
    route = resolve_stimulation_route(mode)
    assert route.direct_enabled is direct
    assert route.sensory_enabled is sensory


def test_unknown_sensory_mode_is_rejected():
    with pytest.raises(MechanisticStimulationError, match="Unknown"):
        resolve_stimulation_route("implicit_mix")


def test_microzone_glial_state_has_delay_accumulation_and_recovery():
    state = MicrozoneGlialState(
        microzone_ids=("zone_0", "zone_1"),
        delay_ms=20.0,
        accumulation_tau_ms=40.0,
        recovery_tau_ms=100.0,
        dt_ms=10.0,
    )
    first = state.step({"zone_0": 1.0, "zone_1": 0.0})
    second = state.step({"zone_0": 1.0, "zone_1": 0.0})
    third = state.step({"zone_0": 1.0, "zone_1": 0.0})
    assert first == {"zone_0": 0.0, "zone_1": 0.0}
    assert second == {"zone_0": 0.0, "zone_1": 0.0}
    assert third["zone_0"] > 0.0
    assert third["zone_1"] == 0.0
    accumulated = third["zone_0"]
    for _ in range(20):
        accumulated = state.step({"zone_0": 1.0, "zone_1": 0.0})["zone_0"]
    assert accumulated > third["zone_0"]
    for _ in range(40):
        recovered = state.step({"zone_0": 0.0, "zone_1": 0.0})["zone_0"]
    assert recovered < accumulated


def test_microzone_glial_state_requires_exact_zone_mapping():
    state = MicrozoneGlialState(
        microzone_ids=("zone_0",),
        delay_ms=0.0,
        accumulation_tau_ms=100.0,
        recovery_tau_ms=500.0,
        dt_ms=1.0,
    )
    with pytest.raises(MechanisticStimulationError, match="exactly"):
        state.step({"zone_1": 1.0})


def test_microzone_glial_state_is_bounded_for_coarse_steps():
    state = MicrozoneGlialState(
        microzone_ids=("zone_0",),
        delay_ms=0.0,
        accumulation_tau_ms=1.0,
        recovery_tau_ms=1.0,
        dt_ms=20.0,
    )
    values = [state.step({"zone_0": 1.0})["zone_0"] for _ in range(3)]
    assert values == pytest.approx([0.5, 0.5, 0.5])


def test_sensory_drive_is_disabled_in_direct_only_and_all_off():
    drive = UltrasoundSensoryDrive(
        latency_ms=0.0,
        rise_tau_ms=10.0,
        recovery_tau_ms=20.0,
        adaptation_tau_ms=100.0,
        dt_ms=1.0,
    )
    assert drive.step(1.0, mode="direct_only") == 0.0
    assert drive.step(1.0, mode="all_off") == 0.0
    assert drive.step(1.0, mode="sensory_only") > 0.0
    combined = drive.step(1.0, mode="combined")
    assert combined > 0.0


def test_sensory_drive_has_latency_and_adaptation():
    drive = UltrasoundSensoryDrive(
        latency_ms=2.0,
        rise_tau_ms=2.0,
        recovery_tau_ms=10.0,
        adaptation_tau_ms=5.0,
        dt_ms=1.0,
    )
    assert drive.step(1.0, mode="sensory_only") == 0.0
    assert drive.step(1.0, mode="sensory_only") == 0.0
    early = drive.step(1.0, mode="sensory_only")
    for _ in range(30):
        late = drive.step(1.0, mode="sensory_only")
    assert early > 0.0
    assert late < 1.0
    for _ in range(30):
        recovered = drive.step(0.0, mode="sensory_only")
    assert recovered < late


def test_sensory_drive_is_bounded_for_coarse_steps():
    drive = UltrasoundSensoryDrive(
        latency_ms=0.0,
        rise_tau_ms=1.0,
        recovery_tau_ms=1.0,
        adaptation_tau_ms=1.0,
        dt_ms=20.0,
    )
    active = drive.step(1.0, mode="sensory_only")
    recovered = drive.step(0.0, mode="sensory_only")
    assert active == pytest.approx(1.0)
    assert recovered == pytest.approx(0.0, abs=1e-8)


def test_local_inhibitory_recruitment_requires_local_dominance():
    conductances = {
        "dn_excitatory_glutamatergic": 0.3,
        "dn_inhibitory_local": 0.9,
        "dn_inhibitory_nucleo_olivary": 0.2,
    }
    result = local_inhibitory_recruitment(0.5, conductance_ns=conductances)
    assert result["dn_inhibitory_local"] > result["dn_excitatory_glutamatergic"]
    assert local_inhibitory_recruitment(0.0, conductance_ns=conductances) == {
        cell_type: 0.0 for cell_type in CELL_TYPES
    }
    with pytest.raises(MechanisticStimulationError, match="stronger"):
        local_inhibitory_recruitment(
            1.0,
            conductance_ns={
                "dn_excitatory_glutamatergic": 0.9,
                "dn_inhibitory_local": 0.3,
                "dn_inhibitory_nucleo_olivary": 0.2,
            },
        )


def test_slow_tonic_gaba_maps_microzone_state_to_three_cell_types():
    result = slow_tonic_gaba(
        {"zone_0": 0.5, "zone_1": 0.0},
        maximal_conductance_ns={cell_type: index + 1.0 for index, cell_type in enumerate(CELL_TYPES)},
    )
    assert result["zone_0"]["dn_excitatory_glutamatergic"] == pytest.approx(0.5)
    assert result["zone_0"]["dn_inhibitory_nucleo_olivary"] == pytest.approx(1.5)
    assert all(value == 0.0 for value in result["zone_1"].values())


def test_biphasic_ahp_has_fast_during_and_slow_post_component():
    state = BiphasicAHPState(
        fast_rise_tau_ms=2.0,
        fast_decay_tau_ms=5.0,
        ahp_accumulation_tau_ms=10.0,
        ahp_recovery_tau_ms=50.0,
        dt_ms=1.0,
    )
    unit = {cell_type: 1.0 for cell_type in CELL_TYPES}
    for _ in range(20):
        during = biphasic_AHP(
            state,
            1.0,
            fast_conductance_ns=unit,
            ahp_conductance_ns=unit,
        )
    assert during["fast_mechano_excitation_ns"]["dn_excitatory_glutamatergic"] > 0.9
    for _ in range(15):
        post = biphasic_AHP(
            state,
            0.0,
            fast_conductance_ns=unit,
            ahp_conductance_ns=unit,
        )
    assert post["potassium_ahp_ns"]["dn_excitatory_glutamatergic"] > post[
        "fast_mechano_excitation_ns"
    ]["dn_excitatory_glutamatergic"]


def test_biphasic_ahp_is_bounded_for_coarse_steps():
    state = BiphasicAHPState(
        fast_rise_tau_ms=1.0,
        fast_decay_tau_ms=1.0,
        ahp_accumulation_tau_ms=1.0,
        ahp_recovery_tau_ms=1.0,
        dt_ms=20.0,
    )
    unit = {cell_type: 1.0 for cell_type in CELL_TYPES}
    active = biphasic_AHP(state, 1.0, fast_conductance_ns=unit, ahp_conductance_ns=unit)
    post = biphasic_AHP(state, 0.0, fast_conductance_ns=unit, ahp_conductance_ns=unit)
    assert active["fast_mechano_excitation_ns"]["dn_excitatory_glutamatergic"] == pytest.approx(1.0)
    assert active["potassium_ahp_ns"]["dn_excitatory_glutamatergic"] == pytest.approx(1.0)
    assert post["fast_mechano_excitation_ns"]["dn_excitatory_glutamatergic"] == pytest.approx(0.0, abs=1e-8)
    assert post["potassium_ahp_ns"]["dn_excitatory_glutamatergic"] == pytest.approx(0.0, abs=1e-8)


@pytest.mark.parametrize(
    ("asset_name", "mechanism_id"),
    [
        ("local_inhibitory_recruitment.json", "local_inhibitory_recruitment"),
        ("slow_tonic_gaba.json", "slow_tonic_gaba"),
        ("biphasic_ahp.json", "biphasic_AHP"),
        ("ultrasound_sensory_drive.json", "ultrasound_sensory_drive"),
    ],
)
def test_mechanistic_calibration_assets_remain_hypothesis_only(
    asset_name: str, mechanism_id: str
):
    asset = load_mechanism_calibration(
        CALIBRATION_DIR / asset_name,
        expected_mechanism_id=mechanism_id,
    )
    assert asset.status == "blocked_hypothesis_only"
    assert asset.evidence_level == "hypothesis_only"
    assert not asset.candidate_registry_use_allowed
    with pytest.raises(MechanisticStimulationError, match="Formal mode rejects"):
        load_mechanism_calibration(CALIBRATION_DIR / asset_name, evidence_mode="formal")


@pytest.mark.parametrize(
    ("protocol_name", "mechanism_id", "direction"),
    [
        (
            "suppression_local_inhibitory_recruitment.json",
            "local_inhibitory_recruitment",
            "suppression",
        ),
        ("suppression_slow_tonic_gaba.json", "slow_tonic_gaba", "suppression"),
        (
            "biphasic_enhancement_post_suppression.json",
            "biphasic_AHP",
            "biphasic_enhancement_then_suppression",
        ),
    ],
)
def test_v2_protocol_assets_validate_with_hash_and_hull_checks(
    protocol_name: str, mechanism_id: str, direction: str
):
    protocol = load_mechanistic_protocol(PROTOCOL_DIR / protocol_name)
    assert protocol.status == "blocked_hypothesis_only"
    assert protocol.expected_direction == direction
    assert protocol.suppression_mechanism == mechanism_id
    assert set(protocol.supported_modes) == {
        "direct_only",
        "sensory_only",
        "combined",
        "all_off",
    }
    assert not protocol.formal_network_allowed
    with pytest.raises(MechanisticStimulationError, match="Formal mode rejects"):
        load_mechanistic_protocol(PROTOCOL_DIR / protocol_name, evidence_mode="formal")


def _copy_protocol(tmp_path: Path, name: str) -> tuple[Path, dict[str, object]]:
    source = PROTOCOL_DIR / name
    payload = json.loads(source.read_text(encoding="utf-8"))
    destination = tmp_path / name
    return destination, payload


def test_v2_protocol_rejects_stimulation_outside_evidence_hull(tmp_path: Path):
    path, payload = _copy_protocol(tmp_path, "suppression_slow_tonic_gaba.json")
    payload["stimulation"]["pressure_peak_kpa"] = 301.0
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(MechanisticStimulationError, match="outside"):
        load_mechanistic_protocol(path, verify_assets=False)


def test_v3_protocol_requires_three_sensory_route_assets(tmp_path: Path):
    source = Path("assets/protocols/dn_tus/mechanistic_v3/enhancement_direct_fast_v3.json")
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["sensory_route_assets"].pop("vestibular")
    path = tmp_path / "invalid_v3.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(MechanisticStimulationError, match="auditory, vestibular and somatosensory"):
        load_mechanistic_protocol(path, verify_assets=False)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("phenomenological_i_stim", 10.0),
        ("current_override", -5.0),
        ("cell_type_gain", 2.0),
        ("fast_gain", 1.5),
        ("adapter_type", "dn_tus_phenomenological_i_stim"),
    ],
)
def test_v2_protocol_rejects_arbitrary_current_gain_and_legacy_executor(
    tmp_path: Path, key: str, value: object
):
    path, payload = _copy_protocol(tmp_path, "suppression_local_inhibitory_recruitment.json")
    payload[key] = value
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(MechanisticStimulationError, match="forbidden"):
        load_mechanistic_protocol(path, verify_assets=False)


def test_v2_protocol_detects_asset_hash_mismatch(tmp_path: Path):
    path, payload = _copy_protocol(tmp_path, "suppression_local_inhibitory_recruitment.json")
    reference = payload["mechanism_components"]["local_inhibitory_recruitment"]
    reference["path"] = str(CALIBRATION_DIR / "local_inhibitory_recruitment.json")
    reference["sha256"] = "0" * 64
    sensory = payload["sensory_drive_asset"]
    sensory["path"] = str(CALIBRATION_DIR / "ultrasound_sensory_drive.json")
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(MechanisticStimulationError, match="hash"):
        load_mechanistic_protocol(path)


def test_v2_protocol_requires_all_four_sensory_modes(tmp_path: Path):
    path, payload = _copy_protocol(tmp_path, "suppression_local_inhibitory_recruitment.json")
    payload["supported_modes"] = ["direct_only", "combined", "all_off"]
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(MechanisticStimulationError, match="supported_modes"):
        load_mechanistic_protocol(path, verify_assets=False)
