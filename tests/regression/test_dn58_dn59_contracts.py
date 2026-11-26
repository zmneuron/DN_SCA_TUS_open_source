from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from dn_sca_tus import cli
from dn_sca_tus.paths import legacy_root


def load_module(number: int, directory: str):
    path = legacy_root() / "paper_results" / directory / "run.py"
    spec = importlib.util.spec_from_file_location(f"dnsca_test_dn{number}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def write_csv(path: Path, rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def dn58_rows(provenance="real_biophysical_network_rerun", seed_mismatch=False):
    base = {
        "run_id": "real_run_001", "seed": 123, "local_pressure_kpa": 75,
        "carrier_frequency_hz": 500000, "prf_hz": 700, "duty_cycle": 0.30,
        "sonication_duration_ms": 500, "temperature_rise_c": 0.2,
        "mechanical_index": 0.4, "trpc6_current_pA": 4.0, "piezo_current_pA": 1.5,
        "ca_proxy_or_concentration": 0.2, "kca_ahp_current_pA": 2.0,
        "t_type_ca_current_pA": 0.5, "dn_e_dn_i_local_balance": 1.0,
        "normal_tus_healthy_cost_score": 0.05, "offtarget_score": 0.05,
        "provenance_type": provenance, "source_type": provenance,
        "paired_seed_group": "pair_001", "parameter_set_id": "param_001",
        "split": "heldout", "exporter_id": "real_runner_v1", "trajectory_hash": "abc123",
        "sampling_window": "stim/post", "time_window_start_ms": 0,
        "time_window_end_ms": 500, "source_url_or_doi": "doi:test",
    }
    rows = []
    for condition in ("SCA+TUS", "SCA+sham", "Normal+TUS", "Normal+sham"):
        for cell_type in ("DN_E", "DN_I_local", "DN_I_NO"):
            row = dict(base, condition=condition, cell_type=cell_type)
            row["network_state"] = "SCA" if condition.startswith("SCA") else "Normal"
            if seed_mismatch and condition == "Normal+TUS":
                row["seed"] = 999
            row.update({
                "dn_e_firing_rate_hz": 50 if cell_type == "DN_E" else 0,
                "dn_i_local_firing_rate_hz": 25 if cell_type == "DN_I_local" else 0,
                "dn_i_no_firing_rate_hz": 12 if cell_type == "DN_I_NO" else 0,
                "dn_e_burstiness": 0.4 if cell_type == "DN_E" else 0,
                "dn_e_rebound_peak_hz": 55 if cell_type == "DN_E" else 0,
                "dn_i_no_feedback_risk": 0.1 if cell_type == "DN_I_NO" else 0,
            })
            rows.append(row)
    return rows


def dn59_rows(provenance="real_biophysical_network_rerun", *, seed_mismatch=False, parameter_mismatch=False, trace=True, units=True):
    base = {
        "run_id": "real_run_001", "seed": 123, "pressure_kpa": 75,
        "carrier_hz": 500000, "pulse_repetition_frequency_hz": 700, "duty": 0.30,
        "duration_ms": 500, "temperature_rise_c": 0.2, "mechanical_index": 0.4,
        "trpc6_current_pA": 4.0, "piezo_current_pA": 1.5, "ca_response": 0.2,
        "kca_ahp_current_pA": 2.0, "t_type_ca_current_pA": 0.5,
        "dn_e_dn_i_local_balance": 1.0, "normal_tus_healthy_cost_score": 0.05,
        "offtarget_score": 0.05, "provenance": provenance,
        "provenance_type": provenance, "source_type": provenance,
        "paired_seed_group": "pair_001", "parameter_set_id": "param_001",
        "exporter_id": "real_runner_v1", "source_path": "real_runner_output.csv",
        "window_start_ms": 0, "window_end_ms": 500,
    }
    if units:
        base["dn58_units_confirmed"] = "true"
    rows = []
    for condition in ("SCA+TUS", "SCA+sham", "Normal+TUS", "Normal+sham"):
        for cell_type in ("DN_E", "DN_I_local", "DN_I_NO"):
            row = dict(base, condition=condition, cell_type=cell_type)
            row["network_state"] = "SCA" if condition.startswith("SCA") else "Normal"
            if seed_mismatch and condition == "Normal+TUS":
                row["seed"] = 999
            if parameter_mismatch and condition == "Normal+sham":
                row["pressure_kpa"] = 90
            row["rate_hz"] = 50 if cell_type == "DN_E" else 25 if cell_type == "DN_I_local" else 12
            row["burstiness_index"] = 0.4 if cell_type == "DN_E" else 0
            row["rebound_peak_hz"] = 55 if cell_type == "DN_E" else 0
            row["feedback_risk"] = 0.1 if cell_type == "DN_I_NO" else 0
            if trace:
                row["spike_times_ms"] = f"{condition}|{cell_type}|1,10,20"
            rows.append(row)
    return rows


def test_dn58_field_contract():
    module = load_module(58, "58_dn_direct_tus_real_trajectory_pack_contract")
    fields = {row.field for row in module.build_field_contract(module.load_dn56_schema())}
    assert {"dn_e_firing_rate_hz", "dn_i_local_firing_rate_hz", "dn_i_no_firing_rate_hz", "trajectory_hash"} <= fields
    assert "dn_i_firing_rate_hz" not in fields


def test_dn58_default_blocks(tmp_path):
    summary = load_module(58, "58_dn_direct_tus_real_trajectory_pack_contract").run_experiment(tmp_path)["summary"]
    assert not summary["trajectory_pack_compliance_pass_all"]
    assert summary["mechanism_calibrated_accepted_count"] == 0


def test_dn58_proxy_rejected(tmp_path):
    module = load_module(58, "58_dn_direct_tus_real_trajectory_pack_contract")
    input_path = write_csv(tmp_path / "input.csv", dn58_rows("synthetic_proxy"))
    blocked = module.run_experiment(tmp_path / "out", trajectory_input=input_path)["summary"]["blocked_audits"]
    assert {"real_provenance_type", "real_source_type", "proxy_marker_exclusion"} <= set(blocked)


def test_dn58_real_contract_passes_without_scoring(tmp_path):
    module = load_module(58, "58_dn_direct_tus_real_trajectory_pack_contract")
    input_path = write_csv(tmp_path / "input.csv", dn58_rows())
    summary = module.run_experiment(tmp_path / "out", trajectory_input=input_path)["summary"]
    assert summary["trajectory_pack_compliance_pass_all"] and summary["ready_for_dn57_scoring"]
    assert not summary["dn57_scoring_invoked"] and summary["mechanism_calibrated_accepted_count"] == 0


def test_dn58_seed_mismatch_blocks(tmp_path):
    module = load_module(58, "58_dn_direct_tus_real_trajectory_pack_contract")
    input_path = write_csv(tmp_path / "input.csv", dn58_rows(seed_mismatch=True))
    assert "same_seed_within_group" in module.run_experiment(tmp_path / "out", trajectory_input=input_path)["summary"]["blocked_audits"]


def test_dn58_writes_required_artifacts(tmp_path):
    payload = load_module(58, "58_dn_direct_tus_real_trajectory_pack_contract").run_experiment(tmp_path)
    assert all(Path(path).is_file() for path in payload["outputs"].values())


def test_dn59_default_blocks(tmp_path):
    summary = load_module(59, "59_dn_direct_tus_real_runner_output_adapter").run_experiment(tmp_path)["summary"]
    assert not summary["adapter_pass_all"] and "raw_input_present" in summary["blocked_adapter_audits"]


def test_dn59_real_rows_adapt_without_downstream(tmp_path):
    module = load_module(59, "59_dn_direct_tus_real_runner_output_adapter")
    input_path = write_csv(tmp_path / "input.csv", dn59_rows())
    payload = module.run_experiment(tmp_path / "out", raw_input=input_path)
    assert payload["summary"]["adapter_pass_all"]
    assert not payload["summary"]["dn58_compliance_invoked"]
    with Path(payload["outputs"]["adapted_trajectory"]).open(newline="", encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 12


@pytest.mark.parametrize("provenance", ["synthetic_proxy", "software_path"])
def test_dn59_proxy_provenance_rejected(tmp_path, provenance):
    module = load_module(59, "59_dn_direct_tus_real_runner_output_adapter")
    input_path = write_csv(tmp_path / "input.csv", dn59_rows(provenance))
    assert not module.run_experiment(tmp_path / "out", raw_input=input_path)["summary"]["adapter_pass_all"]


def test_dn59_synthetic_cli_fails_fast(tmp_path):
    input_path = write_csv(tmp_path / "input.csv", dn59_rows("synthetic_proxy"))
    output_dir = tmp_path / "out"
    exit_code = cli.main(
        [
            "extension",
            "run",
            "dn59",
            "--input",
            str(input_path),
            "--output-dir",
            str(output_dir),
        ]
    )
    summary = json.loads(
        (output_dir / "dn59_real_runner_output_adapter_summary.json").read_text(encoding="utf-8")
    )
    assert exit_code == 1
    assert not summary["adapter_pass_all"]
    assert summary["mechanism_calibrated_accepted_count"] == 0


def test_dn59_metadata_only_hash_rejected(tmp_path):
    module = load_module(59, "59_dn_direct_tus_real_runner_output_adapter")
    input_path = write_csv(tmp_path / "input.csv", dn59_rows(trace=False))
    summary = module.run_experiment(tmp_path / "out", raw_input=input_path)["summary"]
    assert summary["trajectory_hash_blocked_count"] == 12 and not summary["adapter_pass_all"]


def test_dn59_missing_units_rejected(tmp_path):
    module = load_module(59, "59_dn_direct_tus_real_runner_output_adapter")
    input_path = write_csv(tmp_path / "input.csv", dn59_rows(units=False))
    assert module.run_experiment(tmp_path / "out", raw_input=input_path)["summary"]["unit_audit_blocked_count"] > 0


@pytest.mark.parametrize("mode", ["seed", "parameter"])
def test_dn59_paired_group_mismatch_rejected(tmp_path, mode):
    module = load_module(59, "59_dn_direct_tus_real_runner_output_adapter")
    input_path = write_csv(tmp_path / "input.csv", dn59_rows(seed_mismatch=mode == "seed", parameter_mismatch=mode == "parameter"))
    assert module.run_experiment(tmp_path / "out", raw_input=input_path)["summary"]["paired_group_blocked_count"] == 1


def test_dn59_hash_stable(tmp_path):
    module = load_module(59, "59_dn_direct_tus_real_runner_output_adapter")
    input_path = write_csv(tmp_path / "input.csv", dn59_rows())
    first = module.run_experiment(tmp_path / "one", raw_input=input_path)
    second = module.run_experiment(tmp_path / "two", raw_input=input_path)
    def hashes(payload):
        with Path(payload["outputs"]["adapted_trajectory"]).open(newline="", encoding="utf-8") as handle:
            return [row["trajectory_hash"] for row in csv.DictReader(handle)]
    assert hashes(first) == hashes(second)


def test_dn59_writes_required_artifacts(tmp_path):
    payload = load_module(59, "59_dn_direct_tus_real_runner_output_adapter").run_experiment(tmp_path)
    assert all(Path(path).is_file() for path in payload["outputs"].values())


def test_extension_runner_routes_dn54_and_dn57_inputs(monkeypatch, tmp_path):
    from dn_sca_tus.extensions.dn_direct import runner

    captured = {}

    class Module:
        @staticmethod
        def run_experiment(output_dir, **kwargs):
            captured.update(kwargs)
            return {"summary": {}}

    class Loader:
        def exec_module(self, module):
            return None

    class Spec:
        name = "dnsca_test_extension"
        loader = Loader()

    monkeypatch.setattr(runner, "_extension_dir", lambda extension_id: tmp_path)
    monkeypatch.setattr(
        runner.importlib.util,
        "spec_from_file_location",
        lambda *args: Spec(),
    )
    monkeypatch.setattr(runner.importlib.util, "module_from_spec", lambda spec: Module())
    (tmp_path / "run.py").write_text("", encoding="utf-8")

    runner.run_extension(
        "dn54",
        output_dir=tmp_path / "out54",
        input_path=tmp_path / "pack",
    )
    assert captured["data_pack_dir"] == (tmp_path / "pack").resolve()
    captured.clear()
    runner.run_extension(
        "dn57",
        output_dir=tmp_path / "out57",
        input_path=tmp_path / "trajectory.csv",
    )
    assert captured["trajectory_input"] == (tmp_path / "trajectory.csv").resolve()
