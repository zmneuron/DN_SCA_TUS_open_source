from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .acoustics import build_acoustic_field, validate_acoustic_field_asset
from .analysis import analyze_run
from .assets import verify_assets
from .benchmark import (
    build_dn_tus_nest_simulator,
    calibrate_dn_tus_adapter,
    calibrate_normal_v2,
    run_dn_tus_benchmark,
    run_normal_v2_benchmark,
)
from .benchmark.dn_tus_schema import CELL_TYPES
from .config import Condition, RunSpec
from .environment import doctor_payload
from .evidence_pack import import_evidence_pack
from .extensions.dn_direct import list_extensions, run_extension
from .preregistration import verify_preregistration_freeze
from .promotion import promote_dn_tus
from .registry import load_registry
from .research_data import DATASET_TYPES, sync_open_data
from .simulation import run_model
from .scaffold import build_scaffold
from .validation import (
    CALIBRATION_STAGES,
    MECHANISTIC_BENCHMARK_PROTOCOLS,
    evaluate_mechanistic_dn_tus_readiness,
    preflight_dn_tus_benchmark,
    prepare_dn_tus_calibration_request,
    validate_run,
)


CONDITION_MODELS = {
    Condition.NORMAL.value: "mainline.normal",
    Condition.SCA.value: "mainline.sca",
    Condition.HEALTHY_TUS.value: "mainline.healthy_tus",
    Condition.SCA_TUS_OVERLAY.value: "mainline.sca_tus_overlay",
}

DN_CELL_TYPE_ALIASES = {
    "DN_E": "dn_excitatory_glutamatergic",
    "DN_I_local": "dn_inhibitory_local",
    "DN_I_NO": "dn_inhibitory_nucleo_olivary",
    **{cell_type: cell_type for cell_type in CELL_TYPES},
}


def _json(payload) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def _dn_response_assets(response_dir: Path) -> dict[str, tuple[Path, Path]]:
    response_dir = response_dir.expanduser().resolve()
    return {
        cell_type: (
            response_dir / f"{cell_type}_response_surface.csv",
            response_dir / f"{cell_type}_response_surface_manifest.json",
        )
        for cell_type in CELL_TYPES
    }


def _run_literature_audit(output_dir: Path, *, audit_only: bool) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/dn_tus_literature_audit.py"
    command = [sys.executable, str(script), "--output-dir", str(output_dir)]
    if audit_only:
        command.append("--audit-only")
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "passed": False,
            "status": "literature_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_sca_tus_bridge_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_sca_dn_tus_state_bridge.py"
    output = output_dir.expanduser().resolve() / "sca_dn_tus_state_bridge_gate.json"
    completed = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "sca_tus_bridge_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_dn_inhibitory_subtype_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_dn_inhibitory_subtype_evidence.py"
    output_dir = output_dir.expanduser().resolve()
    output = output_dir / "dn_inhibitory_subtype_evidence.json"
    download_audit = output_dir / "download_attempt_audit.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(script),
            "--output",
            str(output),
            "--download-audit",
            str(download_audit),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "dn_inhibitory_subtype_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_sca_dn_subtype_gap_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_sca_dn_subtype_gap_evidence.py"
    output = output_dir.expanduser().resolve() / "sca_dn_subtype_gap_evidence.json"
    completed = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "sca_dn_subtype_gap_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_pc_dcn_timing_probe_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_pc_dcn_timing_probe.py"
    output = output_dir.expanduser().resolve() / "pc_dcn_timing_probe_audit.json"
    completed = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "pc_dcn_timing_probe_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_full_network_timing_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_full_network_timing.py"
    output = output_dir.expanduser().resolve() / "full_network_timing_audit.json"
    completed = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "full_network_timing_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_pc_dn_common_input_control_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_pc_dn_common_input_controls.py"
    output = output_dir.expanduser().resolve() / "common_input_control_audit.json"
    completed = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "pc_dn_common_input_control_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_corrected_pc_dn_common_input_control_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_pc_dn_common_input_controls_corrected.py"
    output = output_dir.expanduser().resolve() / "common_input_control_audit.json"
    completed = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "corrected_pc_dn_common_input_control_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_pc_dn_source_silencing_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_pc_dn_source_silencing.py"
    output = output_dir.expanduser().resolve() / "source_silencing_audit.json"
    completed = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "pc_dn_source_silencing_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_experimental_pc_dn_intervention_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_experimental_pc_dn_intervention_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "experimental_pc_dn_intervention_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_direct_vs_sensory_control_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_direct_vs_sensory_control_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "direct_vs_sensory_control_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_animal_obus_psd_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_animal_obus_psd_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "animal_obus_psd_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_direct_cellular_mechanism_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_direct_cellular_mechanism_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "direct_cellular_mechanism_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_dn_intrinsic_mechanism_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_dn_intrinsic_mechanism_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "dn_intrinsic_mechanism_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_dn_ahp_gaba_mechanism_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_dn_ahp_gaba_mechanism_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "dn_ahp_gaba_mechanism_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_sca1_disease_state_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_sca1_disease_state_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "sca1_disease_state_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_sca1_dcn_cell_resolved_access_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_sca1_dcn_cell_resolved_access_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "sca1_dcn_cell_resolved_access_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_sca1_dcn_celltype_trend_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_sca1_dcn_celltype_trend_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "sca1_dcn_celltype_trend_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_sca1_dcn_animal_pseudobulk_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_sca1_dcn_animal_pseudobulk_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "sca1_dcn_animal_pseudobulk_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_2026_cerebellar_tus_update_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_2026_cerebellar_tus_update_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "cerebellar_tus_2026_update_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_sca1_metadata_correction_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_sca1_metadata_correction_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "sca1_metadata_correction_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_sca1_dcn_coarse_identity_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_sca1_dcn_coarse_identity_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "sca1_dcn_coarse_identity_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_mouse_biphasic_and_deaf_control_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_mouse_biphasic_and_deaf_control_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "mouse_biphasic_and_deaf_control_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_s1_pom_bidirectional_access_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_s1_pom_bidirectional_access_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "s1_pom_bidirectional_access_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_s1_pom_live_repository_audit(output: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_s1_pom_live_repositories.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output", str(output.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "s1_pom_live_repository_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_s1_artifact_control_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_s1_artifact_control_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "s1_artifact_control_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_rat_skull_sonogenetic_acoustic_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_rat_skull_sonogenetic_acoustic_evidence.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "rat_skull_sonogenetic_acoustic_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_v35_safety_reproduction_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_v35_safety_reproduction.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "v35_safety_reproduction_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_formal_temperature_provenance_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_formal_temperature_provenance_gate.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "formal_temperature_provenance_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_formal_acoustic_provenance_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_formal_acoustic_provenance_gate.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "formal_acoustic_provenance_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_evidence_pack_local_dose_provenance_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/audit_evidence_pack_local_dose_provenance_gate.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "formal_evidence_pack_local_dose_provenance_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_cerebellar_thermal_behavior_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_cerebellar_thermal_behavior_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "cerebellar_thermal_behavior_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_local_dose_asset_registry_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/audit_local_dose_asset_registry_gate.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "local_dose_asset_registry_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_cerebellar_protocol_resolution_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/audit_cerebellar_protocol_resolution.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "cerebellar_protocol_resolution_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_cerebellar_cortex_dcn_2026_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_cerebellar_cortex_dcn_2026_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "cerebellar_cortex_dcn_2026_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_cerebellar_figure_trend_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_cerebellar_figure_trend_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "cerebellar_figure_trend_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_cerebellar_author_data_request_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_cerebellar_author_data_request_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "cerebellar_author_data_request_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_v1_deaf_direct_response_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_v1_deaf_direct_response_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "v1_deaf_direct_response_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_s1_pom_final_access_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_s1_pom_final_access_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "s1_pom_final_access_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_lcn_version_repository_refresh_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_lcn_version_repository_refresh_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "lcn_version_repository_refresh_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_dcn_modeling_code_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_dcn_modeling_code_audit.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "dcn_modeling_code_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_lcn_author_data_request_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_lcn_author_data_request_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "lcn_author_data_request_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_drg_somatosensory_mechanism_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_drg_somatosensory_mechanism_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "drg_somatosensory_mechanism_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_human_dcn_targeting_design_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_human_dcn_targeting_design_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "human_dcn_targeting_design_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_formal_navigation_provenance_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/audit_formal_navigation_provenance_gate.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "formal_navigation_provenance_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_navigation_shifted_field_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/audit_navigation_shifted_field_gate.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "navigation_shifted_field_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_rat_dn_anatomy_asset_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_rat_dn_anatomy_assets.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "rat_dn_anatomy_asset_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_ratlas_crossmodal_pc_proxy_audit(output_dir: Path) -> tuple[int, dict]:
    script = Path(__file__).resolve().parents[2] / "scripts/research/build_ratlas_crossmodal_pc_proxy.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "ratlas_crossmodal_pc_proxy_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_fischer_ratlas_registration_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_fischer_ratlas_registration_feasibility.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "fischer_ratlas_registration_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_whs_purkinje_spatial_proxy_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_whs_purkinje_spatial_proxy.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "whs_purkinje_spatial_proxy_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_whs_rat_pv_histology_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_whs_rat_pv_histology_audit.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "whs_rat_pv_histology_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_whs_v4_coordinate_pilot_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_whs_v4_coordinate_reprocessing_pilot.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "whs_v4_coordinate_pilot_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_whs_v4_section_mapping_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_whs_v4_section_mapping_audit.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "whs_v4_section_mapping_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_whs_v4_multi_animal_pv_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_whs_v4_multi_animal_pv_audit.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "whs_v4_multi_animal_pv_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_purkinje_identity_open_data_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_purkinje_identity_open_data_audit.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "purkinje_identity_open_data_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_purkinje_author_data_request_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_purkinje_author_data_request_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "purkinje_author_data_request_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_skull_vibration_control_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_skull_vibration_control_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "skull_vibration_control_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_clean_mouse_access_recovery_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_clean_mouse_access_recovery_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "clean_mouse_access_recovery_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_deaf_motor_control_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_deaf_motor_control_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "deaf_motor_control_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_vestibular_coablation_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_vestibular_coablation_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "vestibular_coablation_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_vestibular_specific_control_design_audit(
    output_dir: Path,
) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_vestibular_specific_control_design_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "vestibular_specific_control_design_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_nociceptive_fiber_control_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_nociceptive_fiber_control_evidence.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "nociceptive_fiber_control_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def _run_direct_dn_repository_audit(output_dir: Path) -> tuple[int, dict]:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts/research/build_direct_dn_repository_audit.py"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--output-dir", str(output_dir.expanduser().resolve())],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "direct_dn_repository_audit_execution_failed",
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    return completed.returncode, payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dnsca", description="Portable DN-SCA-TUS model CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    assets = sub.add_parser("assets")
    assets.add_subparsers(dest="assets_command", required=True).add_parser("verify")
    research = sub.add_parser("research")
    research_sub = research.add_subparsers(dest="research_command", required=True)
    research_sync = research_sub.add_parser("sync-open-data")
    research_sync.add_argument("--dataset", choices=sorted(DATASET_TYPES), required=True)
    research_sync.add_argument("--manifest", type=Path)
    research_sync.add_argument("--output-dir", type=Path, required=True)
    research_sync.add_argument("--allow-network", action="store_true")
    literature_audit = research_sub.add_parser("literature-audit")
    literature_audit.add_argument(
        "--topic",
        choices=["dn-tus-real-bidirectional"],
        required=True,
    )
    literature_audit.add_argument("--output-dir", type=Path, required=True)
    literature_audit.add_argument("--audit-only", action="store_true")
    evidence_import = research_sub.add_parser("import-dn-tus-data")
    evidence_import.add_argument("--manifest", type=Path, required=True)
    evidence_import.add_argument("--output-dir", type=Path, required=True)
    freeze_verify = research_sub.add_parser("verify-dn-tus-freeze")
    freeze_verify.add_argument("--manifest", type=Path, required=True)
    sca_tus_bridge = research_sub.add_parser("audit-sca-tus-bridge")
    sca_tus_bridge.add_argument("--output-dir", type=Path, required=True)
    inhibitory_subtypes = research_sub.add_parser("audit-dn-inhibitory-subtypes")
    inhibitory_subtypes.add_argument("--output-dir", type=Path, required=True)
    sca_dn_subtype_gap = research_sub.add_parser("audit-sca-dn-subtype-gap")
    sca_dn_subtype_gap.add_argument("--output-dir", type=Path, required=True)
    pc_dcn_timing = research_sub.add_parser("audit-pc-dcn-timing-probe")
    pc_dcn_timing.add_argument("--output-dir", type=Path, required=True)
    full_network_timing = research_sub.add_parser("audit-full-network-timing")
    full_network_timing.add_argument("--output-dir", type=Path, required=True)
    common_input_controls = research_sub.add_parser("audit-pc-dn-common-input-controls")
    common_input_controls.add_argument("--output-dir", type=Path, required=True)
    corrected_common_input_controls = research_sub.add_parser("audit-pc-dn-common-input-controls-corrected")
    corrected_common_input_controls.add_argument("--output-dir", type=Path, required=True)
    source_silencing = research_sub.add_parser("audit-pc-dn-source-silencing")
    source_silencing.add_argument("--output-dir", type=Path, required=True)
    experimental_pc_dn = research_sub.add_parser("audit-experimental-pc-dn-intervention")
    experimental_pc_dn.add_argument("--output-dir", type=Path, required=True)
    direct_vs_sensory = research_sub.add_parser("audit-direct-vs-sensory-controls")
    direct_vs_sensory.add_argument("--output-dir", type=Path, required=True)
    animal_obus = research_sub.add_parser("audit-animal-obus-psd")
    animal_obus.add_argument("--output-dir", type=Path, required=True)
    direct_cellular = research_sub.add_parser("audit-direct-cellular-mechanism")
    direct_cellular.add_argument("--output-dir", type=Path, required=True)
    dn_intrinsic = research_sub.add_parser("audit-dn-intrinsic-mechanisms")
    dn_intrinsic.add_argument("--output-dir", type=Path, required=True)
    dn_ahp_gaba = research_sub.add_parser("audit-dn-ahp-gaba-mechanisms")
    dn_ahp_gaba.add_argument("--output-dir", type=Path, required=True)
    sca1_disease = research_sub.add_parser("audit-sca1-disease-state")
    sca1_disease.add_argument("--output-dir", type=Path, required=True)
    sca1_dcn_access = research_sub.add_parser("audit-sca1-dcn-cell-resolved-access")
    sca1_dcn_access.add_argument("--output-dir", type=Path, required=True)
    sca1_dcn_trends = research_sub.add_parser("audit-sca1-dcn-celltype-trends")
    sca1_dcn_trends.add_argument("--output-dir", type=Path, required=True)
    sca1_dcn_pseudobulk = research_sub.add_parser("audit-sca1-dcn-animal-pseudobulk")
    sca1_dcn_pseudobulk.add_argument("--output-dir", type=Path, required=True)
    cerebellar_tus_2026 = research_sub.add_parser("audit-2026-cerebellar-tus-update")
    cerebellar_tus_2026.add_argument("--output-dir", type=Path, required=True)
    sca1_metadata_correction = research_sub.add_parser("audit-sca1-metadata-correction")
    sca1_metadata_correction.add_argument("--output-dir", type=Path, required=True)
    sca1_dcn_coarse_identity = research_sub.add_parser("audit-sca1-dcn-coarse-identity")
    sca1_dcn_coarse_identity.add_argument("--output-dir", type=Path, required=True)
    mouse_biphasic_deaf = research_sub.add_parser("audit-mouse-biphasic-deaf-controls")
    mouse_biphasic_deaf.add_argument("--output-dir", type=Path, required=True)
    s1_pom_bidirectional = research_sub.add_parser("audit-s1-pom-bidirectional-access")
    s1_pom_bidirectional.add_argument("--output-dir", type=Path, required=True)
    s1_pom_live = research_sub.add_parser("audit-s1-pom-live-repositories")
    s1_pom_live.add_argument("--output", type=Path, required=True)
    s1_artifact_controls = research_sub.add_parser("audit-s1-artifact-controls")
    s1_artifact_controls.add_argument("--output-dir", type=Path, required=True)
    rat_skull_sonogenetic = research_sub.add_parser("audit-rat-skull-sonogenetic-acoustics")
    rat_skull_sonogenetic.add_argument("--output-dir", type=Path, required=True)
    v35_safety = research_sub.add_parser("audit-v35-safety-reproduction")
    v35_safety.add_argument("--output-dir", type=Path, required=True)
    formal_temperature = research_sub.add_parser("audit-formal-temperature-provenance")
    formal_temperature.add_argument("--output-dir", type=Path, required=True)
    formal_acoustic = research_sub.add_parser("audit-formal-acoustic-provenance")
    formal_acoustic.add_argument("--output-dir", type=Path, required=True)
    formal_local_dose = research_sub.add_parser("audit-formal-local-dose-provenance")
    formal_local_dose.add_argument("--output-dir", type=Path, required=True)
    cerebellar_thermal_behavior = research_sub.add_parser(
        "audit-cerebellar-thermal-behavior"
    )
    cerebellar_thermal_behavior.add_argument("--output-dir", type=Path, required=True)
    local_dose_asset_registry = research_sub.add_parser(
        "audit-local-dose-asset-registry"
    )
    local_dose_asset_registry.add_argument("--output-dir", type=Path, required=True)
    cerebellar_protocol_resolution = research_sub.add_parser(
        "audit-cerebellar-protocol-resolution"
    )
    cerebellar_protocol_resolution.add_argument("--output-dir", type=Path, required=True)
    cerebellar_cortex_dcn_2026 = research_sub.add_parser(
        "audit-cerebellar-cortex-dcn-2026"
    )
    cerebellar_cortex_dcn_2026.add_argument("--output-dir", type=Path, required=True)
    cerebellar_figure_trends = research_sub.add_parser(
        "audit-cerebellar-figure-trends"
    )
    cerebellar_figure_trends.add_argument("--output-dir", type=Path, required=True)
    cerebellar_author_request = research_sub.add_parser(
        "audit-cerebellar-author-data-request"
    )
    cerebellar_author_request.add_argument("--output-dir", type=Path, required=True)
    v1_deaf_direct = research_sub.add_parser(
        "audit-v1-deaf-direct-response"
    )
    v1_deaf_direct.add_argument("--output-dir", type=Path, required=True)
    s1_pom_final = research_sub.add_parser(
        "audit-s1-pom-final-access"
    )
    s1_pom_final.add_argument("--output-dir", type=Path, required=True)
    lcn_version_repository = research_sub.add_parser(
        "audit-lcn-version-repository-refresh"
    )
    lcn_version_repository.add_argument("--output-dir", type=Path, required=True)
    drg_somatosensory = research_sub.add_parser(
        "audit-drg-somatosensory-mechanism"
    )
    drg_somatosensory.add_argument("--output-dir", type=Path, required=True)
    human_dcn_targeting = research_sub.add_parser(
        "audit-human-dcn-targeting-design"
    )
    human_dcn_targeting.add_argument("--output-dir", type=Path, required=True)
    formal_navigation = research_sub.add_parser(
        "audit-formal-navigation-provenance"
    )
    formal_navigation.add_argument("--output-dir", type=Path, required=True)
    navigation_shifted_fields = research_sub.add_parser(
        "audit-navigation-shifted-fields"
    )
    navigation_shifted_fields.add_argument("--output-dir", type=Path, required=True)
    rat_dn_anatomy = research_sub.add_parser("audit-rat-dn-anatomy-assets")
    rat_dn_anatomy.add_argument("--output-dir", type=Path, required=True)
    ratlas_crossmodal = research_sub.add_parser("audit-ratlas-crossmodal-pc-proxy")
    ratlas_crossmodal.add_argument("--output-dir", type=Path, required=True)
    fischer_ratlas_registration = research_sub.add_parser(
        "audit-fischer-ratlas-registration"
    )
    fischer_ratlas_registration.add_argument("--output-dir", type=Path, required=True)
    whs_purkinje_spatial_proxy = research_sub.add_parser(
        "audit-whs-purkinje-spatial-proxy"
    )
    whs_purkinje_spatial_proxy.add_argument("--output-dir", type=Path, required=True)
    whs_rat_pv_histology = research_sub.add_parser(
        "audit-whs-rat-pv-histology"
    )
    whs_rat_pv_histology.add_argument("--output-dir", type=Path, required=True)
    whs_v4_coordinate_pilot = research_sub.add_parser(
        "audit-whs-v4-coordinate-pilot"
    )
    whs_v4_coordinate_pilot.add_argument("--output-dir", type=Path, required=True)
    whs_v4_section_mapping = research_sub.add_parser(
        "audit-whs-v4-section-mapping"
    )
    whs_v4_section_mapping.add_argument("--output-dir", type=Path, required=True)
    whs_v4_multi_animal_pv = research_sub.add_parser(
        "audit-whs-v4-multi-animal-pv"
    )
    whs_v4_multi_animal_pv.add_argument("--output-dir", type=Path, required=True)
    purkinje_identity_open_data = research_sub.add_parser(
        "audit-purkinje-identity-open-data"
    )
    purkinje_identity_open_data.add_argument("--output-dir", type=Path, required=True)
    purkinje_author_data_request = research_sub.add_parser(
        "audit-purkinje-author-data-request"
    )
    purkinje_author_data_request.add_argument("--output-dir", type=Path, required=True)
    skull_vibration_control = research_sub.add_parser(
        "audit-skull-vibration-control"
    )
    skull_vibration_control.add_argument("--output-dir", type=Path, required=True)
    clean_mouse_access_recovery = research_sub.add_parser(
        "audit-clean-mouse-access-recovery"
    )
    clean_mouse_access_recovery.add_argument("--output-dir", type=Path, required=True)
    deaf_motor_control = research_sub.add_parser(
        "audit-deaf-motor-control"
    )
    deaf_motor_control.add_argument("--output-dir", type=Path, required=True)
    vestibular_coablation = research_sub.add_parser(
        "audit-vestibular-coablation"
    )
    vestibular_coablation.add_argument("--output-dir", type=Path, required=True)
    vestibular_specific_control_design = research_sub.add_parser(
        "audit-vestibular-specific-control-design"
    )
    vestibular_specific_control_design.add_argument(
        "--output-dir", type=Path, required=True
    )
    nociceptive_fiber_control = research_sub.add_parser(
        "audit-nociceptive-fiber-control"
    )
    nociceptive_fiber_control.add_argument(
        "--output-dir", type=Path, required=True
    )
    direct_dn_repository = research_sub.add_parser(
        "audit-direct-dn-repositories"
    )
    direct_dn_repository.add_argument("--output-dir", type=Path, required=True)
    lcn_author_data_request = research_sub.add_parser(
        "audit-lcn-author-data-request"
    )
    lcn_author_data_request.add_argument("--output-dir", type=Path, required=True)
    dcn_modeling_code = research_sub.add_parser("audit-dcn-modeling-code")
    dcn_modeling_code.add_argument("--output-dir", type=Path, required=True)
    acoustic = sub.add_parser("acoustic")
    acoustic_sub = acoustic.add_subparsers(dest="acoustic_command", required=True)
    acoustic_build = acoustic_sub.add_parser("build")
    acoustic_build.add_argument("--anatomy-config", type=Path, required=True)
    acoustic_build.add_argument("--transducer-config", type=Path, required=True)
    acoustic_build.add_argument("--output", type=Path, required=True)
    acoustic_validate = acoustic_sub.add_parser("validate")
    acoustic_validate.add_argument("--field", type=Path, required=True)
    acoustic_validate.add_argument("--scaffold", type=Path, required=True)
    scaffold = sub.add_parser("scaffold")
    scaffold_sub = scaffold.add_subparsers(dest="scaffold_command", required=True)
    scaffold_build = scaffold_sub.add_parser("build")
    scaffold_build.add_argument("--condition", choices=["normal", "normal-v2", "sca"], required=True)
    scaffold_build.add_argument("--output", type=Path, required=True)
    scaffold_build.add_argument("--force", action="store_true")
    run = sub.add_parser("run")
    choice = run.add_mutually_exclusive_group(required=True)
    choice.add_argument("--condition", choices=sorted(CONDITION_MODELS))
    choice.add_argument("--model")
    run.add_argument("--output-dir", type=Path, default=Path("runs"))
    run.add_argument("--n-runs", type=int, default=1)
    run.add_argument("--seed-base", type=int)
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--stimulation-config", type=Path)
    analyze = sub.add_parser("analyze")
    analyze.add_argument("--run-dir", type=Path, required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("--run-dir", type=Path)
    validate.add_argument("--strict", action="store_true")
    validate_sub = validate.add_subparsers(dest="validate_model")
    dn_tus_validate = validate_sub.add_parser("dn-tus")
    dn_tus_validate.add_argument("--strict", action="store_true")
    dn_tus_validate.add_argument(
        "--model",
        choices=sorted(
            model_id
            for model_id in load_registry()
            if model_id.startswith("research.normal_v2_dn_tus_")
            or model_id.startswith("research.open_data_dn_tus_")
        ),
        required=True,
    )
    dn_tus_validate.add_argument(
        "--output",
        type=Path,
        default=Path("research/dn_tus_mechanistic_readiness_20260717.json"),
    )
    benchmark = sub.add_parser("benchmark")
    benchmark_sub = benchmark.add_subparsers(dest="benchmark_model", required=True)
    normal_v2_benchmark = benchmark_sub.add_parser("normal-v2")
    normal_v2_benchmark.add_argument("--protocol", choices=["intrinsic", "rebound", "pc-timing", "synapse", "no-io-loop", "network"], required=True)
    normal_v2_benchmark.add_argument("--output-dir", type=Path, required=True)
    normal_v2_benchmark.add_argument("--seed", type=int, default=26050800)
    dn_tus_benchmark = benchmark_sub.add_parser("dn-tus")
    dn_tus_benchmark.add_argument(
        "--protocol",
        choices=[
            "dn-e-cell-response",
            "dn-i-local-cell-response",
            "dn-i-no-cell-response",
            "bidirectional",
            "confound",
            "network",
            *MECHANISTIC_BENCHMARK_PROTOCOLS,
        ],
        required=True,
    )
    dn_tus_benchmark.add_argument("--protocol-asset", type=Path)
    dn_tus_benchmark.add_argument("--stimulation-config", type=Path)
    dn_tus_benchmark.add_argument(
        "--response-dir", type=Path, default=Path("assets/calibration/dn_tus")
    )
    dn_tus_benchmark.add_argument("--output-dir", type=Path, required=True)
    dn_tus_benchmark.add_argument("--seed", type=int, default=26050800)
    dn_tus_benchmark.add_argument("--n-runs", type=int, default=10)
    calibrate = sub.add_parser("calibrate")
    calibrate_sub = calibrate.add_subparsers(dest="calibrate_model", required=True)
    normal_v2_calibrate = calibrate_sub.add_parser("normal-v2")
    normal_v2_calibrate.add_argument("--stage", choices=["intrinsic", "synapse", "network"], required=True)
    normal_v2_calibrate.add_argument("--output-dir", type=Path, required=True)
    normal_v2_calibrate.add_argument("--seed", type=int, default=26050800)
    normal_v2_calibrate.add_argument("--maxiter", type=int, default=5)
    dn_tus_calibrate = calibrate_sub.add_parser("dn-tus")
    dn_tus_calibrate.add_argument("--stage", choices=CALIBRATION_STAGES)
    dn_tus_calibrate.add_argument("--evidence-mode", choices=["formal", "hypothesis-only"])
    dn_tus_calibrate.add_argument("--until-pass", action="store_true")
    dn_tus_calibrate.add_argument("--max-rounds", type=int, default=3)
    dn_tus_calibrate.add_argument("--cell-type", choices=sorted(DN_CELL_TYPE_ALIASES))
    dn_tus_calibrate.add_argument("--response-asset", type=Path)
    dn_tus_calibrate.add_argument("--response-manifest", type=Path)
    dn_tus_calibrate.add_argument("--protocol-asset", type=Path)
    dn_tus_calibrate.add_argument("--output-dir", type=Path, required=True)
    dn_tus_calibrate.add_argument("--seed", type=int, default=26050800)
    dn_tus_calibrate.add_argument("--maxiter", type=int, default=20)
    dn_tus_calibrate.add_argument("--allow-hypothesis-only", action="store_true")
    extension = sub.add_parser("extension")
    ext_sub = extension.add_subparsers(dest="extension_command", required=True)
    ext_sub.add_parser("list")
    ext_run = ext_sub.add_parser("run")
    ext_run.add_argument("extension_id", choices=list_extensions())
    ext_run.add_argument("--input", type=Path)
    ext_run.add_argument("--output-dir", type=Path, required=True)
    ext_run.add_argument("--seed", type=int)
    ext_run.add_argument("--n-runs", type=int, default=1)
    promote = sub.add_parser("promote")
    promote_sub = promote.add_subparsers(dest="promote_model", required=True)
    dn_tus_promote = promote_sub.add_parser("dn-tus")
    dn_tus_promote.add_argument("--readiness-report", type=Path, required=True)
    dn_tus_promote.add_argument(
        "--target",
        choices=["mainline.normal_v2_dn_tus_candidate"],
        required=True,
    )
    sub.add_parser("models")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "doctor":
        payload = doctor_payload()
        _json(payload)
        return 0 if all(row["passed"] for row in payload) else 1
    if args.command == "assets":
        checks = [row.__dict__ for row in verify_assets()]
        _json(checks)
        return 0 if all(row["exists"] and row["hash_matches"] for row in checks) else 1
    if args.command == "research":
        if args.research_command == "literature-audit":
            returncode, payload = _run_literature_audit(
                args.output_dir,
                audit_only=args.audit_only,
            )
            _json(payload)
            return 0 if returncode == 0 and payload.get("passed") is True else 1
        if args.research_command == "import-dn-tus-data":
            payload = import_evidence_pack(args.manifest, args.output_dir)
            _json(payload)
            return 0 if payload.get("passed") is True else 1
        if args.research_command == "verify-dn-tus-freeze":
            payload = verify_preregistration_freeze(args.manifest)
            _json(payload)
            return 0 if payload.get("passed") is True else 1
        if args.research_command == "audit-sca-tus-bridge":
            returncode, payload = _run_sca_tus_bridge_audit(args.output_dir)
            _json(payload)
            return 0 if returncode == 0 and payload.get("status") == "blocked_incompatible_disease_and_dn_tus_scaffolds" else 1
        if args.research_command == "audit-dn-inhibitory-subtypes":
            returncode, payload = _run_dn_inhibitory_subtype_audit(args.output_dir)
            _json(payload)
            expected_status = "normal_subtype_cell_level_identity_available_disease_projection_function_and_tus_data_absent"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-sca-dn-subtype-gap":
            returncode, payload = _run_sca_dn_subtype_gap_audit(args.output_dir)
            _json(payload)
            expected_status = "normal_pc_dcn_raw_network_constraint_available_disease_subtype_gap_persists"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-pc-dcn-timing-probe":
            returncode, payload = _run_pc_dcn_timing_probe_audit(args.output_dir)
            _json(payload)
            expected_status = "failed_primary_event_locked_gate_gross_rate_suppression_only"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-full-network-timing":
            returncode, payload = _run_full_network_timing_audit(args.output_dir)
            _json(payload)
            expected_status = "passed_event_locked_timing_but_signed_pc_dn_incompatible"
            return 0 if returncode != 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-pc-dn-common-input-controls":
            returncode, payload = _run_pc_dn_common_input_control_audit(args.output_dir)
            _json(payload)
            expected_status = "invalid_control_duration_mismatch"
            return 0 if returncode != 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-pc-dn-common-input-controls-corrected":
            returncode, payload = _run_corrected_pc_dn_common_input_control_audit(args.output_dir)
            _json(payload)
            expected_status = "failed_signed_specificity_time_and_topology_indistinguishable"
            return 0 if returncode != 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-pc-dn-source-silencing":
            returncode, payload = _run_pc_dn_source_silencing_audit(args.output_dir)
            _json(payload)
            expected_status = "passed_model_rate_causality_with_burst_destabilization_and_unidentified_timing"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-experimental-pc-dn-intervention":
            returncode, payload = _run_experimental_pc_dn_intervention_audit(args.output_dir)
            _json(payload)
            expected_status = "experimental_pc_dn_aggregate_mechanism_available_raw_event_data_absent"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-direct-vs-sensory-controls":
            returncode, payload = _run_direct_vs_sensory_control_audit(args.output_dir)
            _json(payload)
            expected_status = "open_human_auditory_control_data_verified_somatosensory_and_direct_dn_gaps_persist"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-animal-obus-psd":
            returncode, payload = _run_animal_obus_psd_audit(args.output_dir)
            _json(payload)
            expected_status = "animal_local_lfp_psd_trend_verified_without_raw_controls_or_dn_recording"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-direct-cellular-mechanism":
            returncode, payload = _run_direct_cellular_mechanism_audit(args.output_dir)
            _json(payload)
            expected_status = "open_peripheral_cellular_piezo2_blockade_supports_partial_direct_mechanism_without_dn_data"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-dn-intrinsic-mechanisms":
            returncode, payload = _run_dn_intrinsic_mechanism_audit(args.output_dir)
            _json(payload)
            expected_status = "dn_cn_direct_recording_network_inhibition_prior_available_without_ultrasound"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-dn-ahp-gaba-mechanisms":
            returncode, payload = _run_dn_ahp_gaba_mechanism_audit(args.output_dir)
            _json(payload)
            expected_status = "cc_by_dcn_inhibition_rebound_threshold_prior_available_without_ultrasound"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-sca1-disease-state":
            returncode, payload = _run_sca1_disease_state_audit(args.output_dir)
            _json(payload)
            expected_status = "public_sca1_cerebellum_expression_prior_available_without_dn_resolution_or_tus"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-sca1-dcn-cell-resolved-access":
            returncode, payload = _run_sca1_dcn_cell_resolved_access_audit(args.output_dir)
            _json(payload)
            expected_status = "sca1_dcn_cell_resolved_matrix_downloaded_raw_counts_verified"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-sca1-dcn-celltype-trends":
            returncode, payload = _run_sca1_dcn_celltype_trend_audit(args.output_dir)
            _json(payload)
            expected_status = "restricted_publisher_sca1_dcn_age_dependent_expression_trends_available_without_animal_pseudobulk_or_tus"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-sca1-dcn-animal-pseudobulk":
            returncode, payload = _run_sca1_dcn_animal_pseudobulk_audit(args.output_dir)
            _json(payload)
            expected_status = "animal_level_dcn_raw_count_pseudobulk_available_with_metadata_conflict_without_functional_or_tus_evidence"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-2026-cerebellar-tus-update":
            returncode, payload = _run_2026_cerebellar_tus_update_audit(args.output_dir)
            _json(payload)
            expected_status = "2026_cerebellar_tus_network_competitor_evidence_available_without_direct_dn_recording"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-sca1-metadata-correction":
            returncode, payload = _run_sca1_metadata_correction_audit(args.output_dir)
            _json(payload)
            expected_status = "author_corrected_h5ad_genotype_mapping_supported_table_s1_count_columns_unreliable"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-sca1-dcn-coarse-identity":
            returncode, payload = _run_sca1_dcn_coarse_identity_audit(args.output_dir)
            _json(payload)
            expected_status = "disease_dcn_coarse_transcript_identity_available_without_projection_defined_subtypes"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-mouse-biphasic-deaf-controls":
            returncode, payload = _run_mouse_biphasic_and_deaf_control_audit(args.output_dir)
            _json(payload)
            expected_status = "animal_biphasic_and_deaf_auditory_control_trends_available_without_DN_somatosensory_or_formal_raw_fit"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-s1-pom-bidirectional-access":
            returncode, payload = _run_s1_pom_bidirectional_access_audit(args.output_dir)
            _json(payload)
            expected_status = "declared_S1_POm_bidirectional_tactile_design_found_but_DANDI001877_empty_and_legacy_unit_identity_unresolved"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-s1-pom-live-repositories":
            returncode, payload = _run_s1_pom_live_repository_audit(args.output)
            _json(payload)
            return 0 if returncode == 0 and payload.get("direct_dn_optimization_allowed") is False else 1
        if args.research_command == "audit-s1-artifact-controls":
            returncode, payload = _run_s1_artifact_control_audit(args.output_dir)
            _json(payload)
            expected_status = "strong_non_specific_vibration_competitor_without_open_raw_data_or_DN_recording"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-rat-skull-sonogenetic-acoustics":
            returncode, payload = _run_rat_skull_sonogenetic_acoustic_audit(args.output_dir)
            _json(payload)
            expected_status = "open_rat_skull_calibration_and_safety_trends_without_raw_field_or_native_DN_mechanism"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-v35-safety-reproduction":
            returncode, payload = _run_v35_safety_reproduction_audit(args.output_dir)
            _json(payload)
            expected_status = "MI_formula_and_reported_thermal_trend_reproduced_but_candidate_temperature_unidentified"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-formal-temperature-provenance":
            returncode, payload = _run_formal_temperature_provenance_audit(args.output_dir)
            _json(payload)
            expected_status = "formal_temperature_provenance_gate_enforced"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-formal-acoustic-provenance":
            returncode, payload = _run_formal_acoustic_provenance_audit(args.output_dir)
            _json(payload)
            expected_status = "formal_acoustic_license_calibration_backend_and_convergence_provenance_gate_enforced"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-formal-local-dose-provenance":
            returncode, payload = _run_evidence_pack_local_dose_provenance_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "formal_evidence_pack_local_dose_provenance_gate_enforced"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-cerebellar-thermal-behavior":
            returncode, payload = _run_cerebellar_thermal_behavior_audit(args.output_dir)
            _json(payload)
            expected_status = "real_CC_BY_cerebellar_engineering_thermal_and_behavior_data_trend_only"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-local-dose-asset-registry":
            returncode, payload = _run_local_dose_asset_registry_audit(args.output_dir)
            _json(payload)
            expected_status = "formal_local_dose_asset_registry_and_acoustic_audit_binding_enforced"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-cerebellar-protocol-resolution":
            returncode, payload = _run_cerebellar_protocol_resolution_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "version_and_candidate_publication_resolved_but_cerebellar_protocol_still_unidentified"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-cerebellar-cortex-dcn-2026":
            returncode, payload = _run_cerebellar_cortex_dcn_2026_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "target_competition_and_mechanosensitive_prior_without_open_raw_DN_data"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-cerebellar-figure-trends":
            returncode, payload = _run_cerebellar_figure_trend_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "official_figure_level_remote_network_and_seizure_trends_only"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-cerebellar-author-data-request":
            returncode, payload = _run_cerebellar_author_data_request_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "author_contact_and_version_lineage_resolved_but_raw_data_not_obtained"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-v1-deaf-direct-response":
            returncode, payload = _run_v1_deaf_direct_response_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "auditory_isolated_direct_V1_and_bidirectional_network_trends_without_DN_or_somatosensory_control"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-s1-pom-final-access":
            returncode, payload = _run_s1_pom_final_access_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "final_S1_POm_bidirectional_tactile_study_with_official_supplement_but_invalid_empty_DANDI"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-lcn-version-repository-refresh":
            returncode, payload = _run_lcn_version_repository_refresh_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "dual_preprint_versions_verified_no_formal_publication_or_open_raw_EEG_repository"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-drg-somatosensory-mechanism":
            returncode, payload = _run_drg_somatosensory_mechanism_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "open_cell_level_DRG_somatosensory_mechanism_with_corrected_GEO_and_no_DN_transfer"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-human-dcn-targeting-design":
            returncode, payload = _run_human_dcn_targeting_design_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "human_template_DCN_targeting_and_EEG_artifact_constraints_without_open_acoustic_fields"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-formal-navigation-provenance":
            returncode, payload = _run_formal_navigation_provenance_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "formal_navigation_summary_gate_superseded_by_file_backed_v52"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-navigation-shifted-fields":
            returncode, payload = _run_navigation_shifted_field_audit(args.output_dir)
            _json(payload)
            expected_status = "formal_navigation_shifted_field_file_hash_recompute_and_solver_provenance_gate_enforced"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-rat-dn-anatomy-assets":
            returncode, payload = _run_rat_dn_anatomy_asset_audit(args.output_dir)
            _json(payload)
            expected_status = "open_fischer344_deep_cerebellar_nuclei_prior_verified_without_subject_specific_acoustic_registration"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-ratlas-crossmodal-pc-proxy":
            returncode, payload = _run_ratlas_crossmodal_pc_proxy_audit(args.output_dir)
            _json(payload)
            expected_status = "licensed_ratlas_mri_microct_geometry_and_cerebellar_pc_region_proxy_verified_without_hu_or_dn_registration"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-fischer-ratlas-registration":
            returncode, payload = _run_fischer_ratlas_registration_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "fischer_to_ratlas_mask_affine_feasible_but_dn_pc_spatial_identifiability_failed"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-whs-purkinje-spatial-proxy":
            returncode, payload = _run_whs_purkinje_spatial_proxy_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "whs_molecular_layer_research_proxy_spatially_separates_transferred_dn_but_is_not_purkinje_layer"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-whs-rat-pv-histology":
            returncode, payload = _run_whs_rat_pv_histology_audit(args.output_dir)
            _json(payload)
            expected_status = "open_rat_pv_histology_and_whs_v4_anchoring_available_but_purkinje_specific_v4_quantification_absent"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-whs-v4-coordinate-pilot":
            returncode, payload = _run_whs_v4_coordinate_pilot_audit(args.output_dir)
            _json(payload)
            expected_status = "v2_nutil_coordinate_formula_reproduced_but_v4_nonlinear_reprocessing_and_purkinje_identity_unvalidated"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-whs-v4-section-mapping":
            returncode, payload = _run_whs_v4_section_mapping_audit(args.output_dir)
            _json(payload)
            expected_status = "cross_animal_v4_section_mapping_and_single_section_pv_trend_pilot_validated_without_purkinje_identity"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-whs-v4-multi-animal-pv":
            returncode, payload = _run_whs_v4_multi_animal_pv_audit(args.output_dir)
            _json(payload)
            expected_status = "four_animal_whs_v4_pv_object_center_trends_available_without_purkinje_identity"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-purkinje-identity-open-data":
            returncode, payload = _run_purkinje_identity_open_data_audit(args.output_dir)
            _json(payload)
            expected_status = "no_open_adult_rat_purkinje_soma_layer_truth_morphology_prior_only"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-purkinje-author-data-request":
            returncode, payload = _run_purkinje_author_data_request_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "purkinje_author_request_package_ready_but_not_sent_and_no_raw_data_received"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-skull-vibration-control":
            returncode, payload = _run_skull_vibration_control_audit(args.output_dir)
            _json(payload)
            expected_status = "animal_mechanical_vibration_competitor_weakened_without_direct_or_sensory_pathway_identification"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-clean-mouse-access-recovery":
            returncode, payload = _run_clean_mouse_access_recovery_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "paper_declared_public_clean_mouse_data_currently_not_anonymously_retrievable_request_not_sent"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-deaf-motor-control":
            returncode, payload = _run_deaf_motor_control_audit(args.output_dir)
            _json(payload)
            expected_status = "dual_genetic_deaf_and_smoothed_envelope_motor_trends_available_without_raw_EMG_ABR_or_non_auditory_exclusion"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-vestibular-coablation":
            returncode, payload = _run_vestibular_coablation_audit(args.output_dir)
            _json(payload)
            expected_status = "vestibular_coablation_invalidates_pure_auditory_interpretation_and_otolith_ultrasound_remains_unisolated_competitor"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-vestibular-specific-control-design":
            returncode, payload = _run_vestibular_specific_control_design_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "auditory_intact_otoconia_deficient_models_support_future_control_design_without_ultrasound_response_data"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-nociceptive-fiber-control":
            returncode, payload = _run_nociceptive_fiber_control_audit(
                args.output_dir
            )
            _json(payload)
            expected_status = "abstract_level_nociceptive_fiber_selectivity_reported_without_full_methods_raw_data_or_dn_transfer"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-direct-dn-repositories":
            returncode, payload = _run_direct_dn_repository_audit(args.output_dir)
            _json(payload)
            expected_status = "real_mouse_lcn_targeted_lifu_with_downstream_mep_but_no_direct_dn_cellular_repository_data"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-dcn-modeling-code":
            returncode, payload = _run_dcn_modeling_code_audit(args.output_dir)
            _json(payload)
            expected_status = "dcn_biological_and_code_priors_audited_without_direct_dn_ultrasound_identification"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        if args.research_command == "audit-lcn-author-data-request":
            returncode, payload = _run_lcn_author_data_request_audit(args.output_dir)
            _json(payload)
            expected_status = "joint_lcn_mep_eeg_request_package_ready_but_not_sent_and_no_raw_data_received"
            return 0 if returncode == 0 and payload.get("status") == expected_status else 1
        manifest = args.manifest or Path("research/open_data") / f"{args.dataset}_manifest.json"
        report = sync_open_data(
            manifest,
            args.output_dir,
            allow_network=args.allow_network,
        )
        _json(report.to_dict())
        return 0
    if args.command == "acoustic":
        if args.acoustic_command == "build":
            _json(build_acoustic_field(args.anatomy_config, args.transducer_config, args.output))
            return 0
        payload = validate_acoustic_field_asset(args.field, args.scaffold)
        _json(payload)
        return 0 if payload["candidate_gate_passed"] else 1
    if args.command == "models":
        _json({key: {"title": value.title, "evidence_level": value.evidence_level.value} for key, value in load_registry().items()})
        return 0
    if args.command == "scaffold":
        _json(build_scaffold(args.condition, args.output, force=args.force))
        return 0
    if args.command == "run":
        model_id = args.model or CONDITION_MODELS[args.condition]
        entry = load_registry()[model_id]
        spec = RunSpec(
            model_id=model_id,
            output_dir=args.output_dir,
            n_runs=args.n_runs,
            seed_base=args.seed_base if args.seed_base is not None else entry.default_seed_base,
            dry_run=args.dry_run,
            stimulation_config=args.stimulation_config,
        )
        _json(run_model(spec))
        return 0
    if args.command == "analyze":
        _json(analyze_run(args.run_dir))
        return 0
    if args.command == "validate":
        if args.validate_model == "dn-tus":
            payload = evaluate_mechanistic_dn_tus_readiness(
                model_id=args.model,
                strict=args.strict,
                output_path=args.output,
            )
            _json(payload)
            return 0 if payload["formal_candidate_ready"] else 1
        if args.run_dir is None:
            raise SystemExit("dnsca validate requires --run-dir or the dn-tus subcommand")
        payload = validate_run(args.run_dir, strict=args.strict)
        _json(payload)
        return 0 if payload["passed"] else 1
    if args.command == "benchmark":
        if args.benchmark_model == "normal-v2":
            _json(run_normal_v2_benchmark(args.protocol, args.output_dir, seed=args.seed))
            return 0
        if args.protocol in MECHANISTIC_BENCHMARK_PROTOCOLS:
            if args.stimulation_config is None:
                raise SystemExit("mechanistic dn-tus benchmark requires --stimulation-config")
            payload = preflight_dn_tus_benchmark(
                protocol=args.protocol,
                stimulation_config=args.stimulation_config,
                output_dir=args.output_dir,
            )
            _json(payload)
            return 0 if payload["passed"] else 1
        if args.protocol_asset is None:
            raise SystemExit("legacy dn-tus benchmark requires --protocol-asset")
        payload = run_dn_tus_benchmark(
            args.protocol,
            protocol_asset=args.protocol_asset,
            response_assets=_dn_response_assets(args.response_dir),
            output_dir=args.output_dir,
            seed=args.seed,
            n_runs=args.n_runs,
        )
        _json(payload)
        return 0 if payload.get("status") in {"candidate_ready", "validated"} else 1
    if args.command == "calibrate":
        if args.calibrate_model == "normal-v2":
            _json(calibrate_normal_v2(args.stage, args.output_dir, seed=args.seed, maxiter=args.maxiter))
            return 0
        if args.stage is not None:
            if args.evidence_mode is None:
                raise SystemExit("mechanistic dn-tus calibration requires --evidence-mode")
            payload = prepare_dn_tus_calibration_request(
                stage=args.stage,
                evidence_mode=args.evidence_mode,
                until_pass=args.until_pass,
                max_rounds=args.max_rounds,
                output_dir=args.output_dir,
            )
            _json(payload)
            return 0 if payload["passed"] else 1
        required = {
            "--cell-type": args.cell_type,
            "--response-asset": args.response_asset,
            "--response-manifest": args.response_manifest,
            "--protocol-asset": args.protocol_asset,
        }
        missing = [name for name, value in required.items() if value is None]
        if missing:
            raise SystemExit(f"legacy dn-tus calibration missing: {', '.join(missing)}")
        cell_type = DN_CELL_TYPE_ALIASES[args.cell_type]
        simulator = build_dn_tus_nest_simulator(cell_type, args.protocol_asset)
        payload = calibrate_dn_tus_adapter(
            cell_type,
            response_asset=args.response_asset,
            response_manifest=args.response_manifest,
            protocol_asset=args.protocol_asset,
            output_dir=args.output_dir,
            simulator=simulator,
            seed=args.seed,
            maxiter=args.maxiter,
            allow_hypothesis_only=args.allow_hypothesis_only,
        )
        _json(payload)
        return 0 if payload.get("status") in {"candidate_ready", "validated"} else 1
    if args.command == "extension":
        if args.extension_command == "list":
            _json(list_extensions())
            return 0
        payload = run_extension(
            args.extension_id,
            output_dir=args.output_dir,
            input_path=args.input,
            seed=args.seed,
            n_runs=args.n_runs,
        )
        _json(payload)
        extension_pass_fields = {
            "dn54": "compliance_pass_all",
            "dn55": "ready_for_real_biophysical_network_rerun",
            "dn56": "network_rerun_allowed",
            "dn57": "trajectory_gate_scoring_performed",
            "dn58": "trajectory_pack_compliance_pass_all",
            "dn59": "adapter_pass_all",
        }
        pass_field = extension_pass_fields.get(args.extension_id)
        if pass_field is not None:
            return 0 if payload.get("summary", {}).get(pass_field) is True else 1
        return 0
    if args.command == "promote":
        payload = promote_dn_tus(args.readiness_report, target=args.target)
        _json(payload)
        return 0 if payload["formal_candidate_ready"] else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
