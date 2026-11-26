import json
from pathlib import Path

import pytest

from dn_sca_tus.validation.dn_tus_mechanistic import (
    evaluate_mechanistic_dn_tus_readiness,
    preflight_dn_tus_benchmark,
    prepare_dn_tus_calibration_request,
)


def test_current_mechanistic_readiness_is_strictly_blocked(tmp_path: Path):
    report_path = tmp_path / "readiness.json"
    payload = evaluate_mechanistic_dn_tus_readiness(output_path=report_path)
    assert payload["status"] == "blocked"
    assert payload["formal_candidate_ready"] is False
    assert payload["registry"]["research_model_present"] is True
    assert payload["registry"]["formal_candidate_present"] is False
    assert "blocked_acoustic_targeting" in payload["blockers"]
    assert any(
        blocker.startswith("blocked_missing_dn_subtype_ultrasound_data")
        for blocker in payload["blockers"]
    )
    assert json.loads(report_path.read_text(encoding="utf-8"))["status"] == "blocked"


def test_formal_calibration_request_fails_closed(tmp_path: Path):
    payload = prepare_dn_tus_calibration_request(
        stage="fast-channel",
        evidence_mode="formal",
        until_pass=True,
        max_rounds=3,
        output_dir=tmp_path,
    )
    assert payload["status"] == "blocked"
    assert payload["passed"] is False
    assert payload["normal_v2_mutation_allowed"] is False
    assert (tmp_path / "dn_tus_calibration_request.json").is_file()


def test_hypothesis_calibration_request_is_schedulable(tmp_path: Path):
    payload = prepare_dn_tus_calibration_request(
        stage="tonic-gaba",
        evidence_mode="hypothesis-only",
        until_pass=False,
        max_rounds=1,
        output_dir=tmp_path,
    )
    assert payload["status"] == "ready_to_execute"
    assert payload["passed"] is True


def test_calibration_rejects_more_than_three_rounds(tmp_path: Path):
    with pytest.raises(ValueError, match="between 1 and 3"):
        prepare_dn_tus_calibration_request(
            stage="network",
            evidence_mode="hypothesis-only",
            until_pass=True,
            max_rounds=4,
            output_dir=tmp_path,
        )


def test_mechanistic_benchmark_preflight_accepts_research_v2_protocol(tmp_path: Path):
    protocol = tmp_path / "protocol.json"
    protocol.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "protocol_id": "test_enhancement",
                "status": "blocked_hypothesis_only",
            }
        ),
        encoding="utf-8",
    )
    payload = preflight_dn_tus_benchmark(
        protocol="enhancement",
        stimulation_config=protocol,
        output_dir=tmp_path / "benchmark",
    )
    assert payload["status"] == "preflight_passed_research_only"
    assert payload["formal_result_allowed"] is False
    assert payload["normal_v2_mutation_allowed"] is False


def test_mechanistic_benchmark_rejects_v1_protocol(tmp_path: Path):
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps({"schema_version": 1}), encoding="utf-8")
    with pytest.raises(ValueError, match="schema_version 2 or 3"):
        preflight_dn_tus_benchmark(
            protocol="network",
            stimulation_config=protocol,
            output_dir=tmp_path / "benchmark",
        )


def test_mechanistic_benchmark_preflight_accepts_research_v3_protocol(tmp_path: Path):
    protocol = tmp_path / "protocol.json"
    protocol.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "protocol_id": "test_biphasic_v3",
                "status": "blocked_hypothesis_only",
                "ablation_contract": ["potassium_us_off"],
            }
        ),
        encoding="utf-8",
    )
    payload = preflight_dn_tus_benchmark(
        protocol="mechanism-ablation",
        stimulation_config=protocol,
        output_dir=tmp_path / "benchmark",
    )
    assert payload["protocol_schema_version"] == 3
    assert payload["status"] == "preflight_passed_research_only"
