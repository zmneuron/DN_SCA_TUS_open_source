import json
from pathlib import Path

import pytest

from dn_sca_tus.cli import build_parser
from dn_sca_tus.config import RunSpec
from dn_sca_tus.simulation.runner import _dn_stimulation_config


HYPOTHESIS_PROTOCOL = Path(
    "assets/protocols/dn_tus/hypothesis/enhancement_protocol.json"
)
MECHANISTIC_PROTOCOL = Path(
    "assets/protocols/dn_tus/mechanistic/enhancement_direct_gain.json"
)


def test_run_cli_accepts_stimulation_config(tmp_path: Path):
    protocol = tmp_path / "protocol.json"
    args = build_parser().parse_args(
        [
            "run",
            "--model",
            "mainline.normal_v2_dn_tus_candidate",
            "--stimulation-config",
            str(protocol),
        ]
    )
    assert args.stimulation_config == protocol


def test_acoustic_and_dn_tus_commands_parse(tmp_path: Path):
    parser = build_parser()
    acoustic = parser.parse_args(
        [
            "acoustic",
            "build",
            "--anatomy-config",
            "anatomy.yaml",
            "--transducer-config",
            "transducer.yaml",
            "--output",
            str(tmp_path / "field.h5"),
        ]
    )
    benchmark = parser.parse_args(
        [
            "benchmark",
            "dn-tus",
            "--protocol",
            "bidirectional",
            "--protocol-asset",
            "protocol.json",
            "--output-dir",
            str(tmp_path),
        ]
    )
    calibration = parser.parse_args(
        [
            "calibrate",
            "dn-tus",
            "--cell-type",
            "DN_E",
            "--response-asset",
            "surface.csv",
            "--response-manifest",
            "surface.json",
            "--protocol-asset",
            "protocol.json",
            "--output-dir",
            str(tmp_path),
        ]
    )
    assert acoustic.acoustic_command == "build"
    assert benchmark.benchmark_model == "dn-tus"
    assert calibration.cell_type == "DN_E"


def test_mechanistic_dn_tus_commands_parse(tmp_path: Path):
    parser = build_parser()
    literature = parser.parse_args(
        [
            "research",
            "literature-audit",
            "--topic",
            "dn-tus-real-bidirectional",
            "--output-dir",
            str(tmp_path / "evidence"),
        ]
    )
    calibration = parser.parse_args(
        [
            "calibrate",
            "dn-tus",
            "--stage",
            "fast-channel",
            "--evidence-mode",
            "formal",
            "--until-pass",
            "--max-rounds",
            "3",
            "--output-dir",
            str(tmp_path / "calibration"),
        ]
    )
    benchmark = parser.parse_args(
        [
            "benchmark",
            "dn-tus",
            "--protocol",
            "enhancement",
            "--stimulation-config",
            "protocol.json",
            "--output-dir",
            str(tmp_path / "benchmark"),
        ]
    )
    validation = parser.parse_args(
        [
            "validate",
            "dn-tus",
            "--strict",
            "--model",
            "research.normal_v2_dn_tus_mechanistic",
        ]
    )
    evidence_import = parser.parse_args(
        [
            "research",
            "import-dn-tus-data",
            "--manifest",
            "manifest.json",
            "--output-dir",
            str(tmp_path / "imported"),
        ]
    )
    freeze_verify = parser.parse_args(
        [
            "research",
            "verify-dn-tus-freeze",
            "--manifest",
            "freeze.json",
        ]
    )
    bridge_audit = parser.parse_args(
        [
            "research",
            "audit-sca-tus-bridge",
            "--output-dir",
            str(tmp_path / "bridge"),
        ]
    )
    assert literature.research_command == "literature-audit"
    assert calibration.stage == "fast-channel"
    assert calibration.max_rounds == 3
    assert benchmark.stimulation_config == Path("protocol.json")
    assert validation.validate_model == "dn-tus"
    assert validation.strict is True
    assert evidence_import.research_command == "import-dn-tus-data"
    assert freeze_verify.research_command == "verify-dn-tus-freeze"
    assert bridge_audit.research_command == "audit-sca-tus-bridge"


def test_arbitrary_runtime_stimulation_override_is_rejected(tmp_path: Path):
    spec = RunSpec(
        model_id="mainline.normal_v2_candidate",
        output_dir=tmp_path,
        stimulation={"I_stim": 100.0},
    )
    with pytest.raises(ValueError, match="Arbitrary runtime stimulation overrides"):
        _dn_stimulation_config(spec)


def test_hypothesis_protocol_is_isolated_to_research_model(tmp_path: Path):
    spec = RunSpec(
        model_id="research.normal_v2_dn_tus_hypothesis",
        output_dir=tmp_path,
        stimulation_config=HYPOTHESIS_PROTOCOL,
    )
    with pytest.raises(ValueError, match="network protocol is blocked"):
        _dn_stimulation_config(spec, allow_hypothesis_only=False)
    config, inputs = _dn_stimulation_config(spec, allow_hypothesis_only=True)
    assert config["dn_tus_evidence_mode"] == "hypothesis_only"
    assert config["sim_duration"] == 2500.0
    assert HYPOTHESIS_PROTOCOL.resolve() in inputs


def test_mechanistic_protocol_is_isolated_to_mechanistic_research_model(tmp_path: Path):
    spec = RunSpec(
        model_id="research.normal_v2_dn_tus_mechanistic",
        output_dir=tmp_path,
        stimulation_config=MECHANISTIC_PROTOCOL,
    )
    with pytest.raises(Exception):
        _dn_stimulation_config(spec, allow_mechanistic_hypothesis=False)
    config, inputs = _dn_stimulation_config(spec, allow_mechanistic_hypothesis=True)
    assert config["tus_model"] == "dn_mechanistic_conductance"
    assert config["dn_tus_protocol_schema_version"] == 2
    assert config["dn_tus_evidence_mode"] == "hypothesis_only"
    assert set(config["dn_mechanistic_channel_paths"]) == {
        "dn_excitatory_glutamatergic",
        "dn_inhibitory_local",
        "dn_inhibitory_nucleo_olivary",
    }
    assert MECHANISTIC_PROTOCOL.resolve() in inputs


def test_no_io_ablation_maps_to_zero_network_weight(tmp_path: Path):
    payload = json.loads(MECHANISTIC_PROTOCOL.read_text(encoding="utf-8"))
    for section in ("acoustic_field_asset",):
        payload[section]["path"] = str(
            (MECHANISTIC_PROTOCOL.parent / payload[section]["path"]).resolve()
        )
    for section in ("channel_assets", "sensory_route_assets"):
        for reference in payload.get(section, {}).values():
            reference["path"] = str(
                (MECHANISTIC_PROTOCOL.parent / reference["path"]).resolve()
            )
    if "sensory_drive_asset" in payload:
        payload["sensory_drive_asset"]["path"] = str(
            (
                MECHANISTIC_PROTOCOL.parent
                / payload["sensory_drive_asset"]["path"]
            ).resolve()
        )
    for reference in payload.get("mechanism_components", {}).values():
        reference["path"] = str(
            (MECHANISTIC_PROTOCOL.parent / reference["path"]).resolve()
        )
    payload["active_ablations"] = ["no_io_off"]
    protocol = tmp_path / "no_io_off.json"
    protocol.write_text(json.dumps(payload), encoding="utf-8")
    spec = RunSpec(
        model_id="research.normal_v2_dn_tus_mechanistic",
        output_dir=tmp_path,
        stimulation_config=protocol,
    )
    config, _ = _dn_stimulation_config(spec, allow_mechanistic_hypothesis=True)
    assert config["mechanistic_network_ablation_overrides"] == {
        "w__dn_inhibitory_nucleo_olivary_to_io": 0.0
    }
