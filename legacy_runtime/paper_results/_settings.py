import os
import shutil
from pathlib import Path

PAPER_RESULTS_ROOT = Path(__file__).resolve().parent

CANONICAL_ANALYSIS_START_MS = 800.0
CANONICAL_ANALYSIS_END_MS = 1200.0

DEFAULT_PAPER_RESULTS_N_RUNS = 6
DEFAULT_PAPER_RESULTS_SEED_BASE = 26040800
MIN_RUN_LEVEL_REPLICATES = 6

CANONICAL_NORMAL_H5 = "dentate_nucleus_20260107.h5"
CANONICAL_SCA_H5 = "dentate_nucleus_20260108SCA.h5"
CANONICAL_TUS_H5 = "tus_dn_electrophys.h5"
CANONICAL_TUS_HEALTHY_H5 = "tus_healthy_dn_electrophys.h5"
CANONICAL_PARAMS_SNAPSHOT_JSON = str(PAPER_RESULTS_ROOT / "configs" / "paper_params_snapshot.json")
ARCHIVE_ROOT = str(PAPER_RESULTS_ROOT / "archive")
RUN_LOGS_ROOT = str(PAPER_RESULTS_ROOT / "run_logs")

# Canonical SCA pathology override kept fixed for the 02 pathology baseline.
CANONICAL_SCA_PATHOLOGY_SIM_PARAM_OVERRIDES = {
    "w__purkinje_to_dn_excitatory_glutamatergic": -1.2,
}

# Paper replacement decision formally locked after the confirmatory cv2 triplet.
CANONICAL_TUS_RECOVERY_SELECTION = "frontier_dual_axis_lead"
CANONICAL_TUS_RECOVERY_SELECTION_NOTE = (
    "Locked historical canonical is a calibrated overlay, not a TUS-only effect: it combines "
    "PC-targeted TUS surrogate current with explicit PC-DN/DN_I network calibration overrides. "
    "It remains historical evidence for the prior mainline but cannot be upgraded until the "
    "real-placement, matched-scaffold, and stim-only construction gates are rerun."
)
CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES = {
    "w__purkinje_to_dn_excitatory_glutamatergic": -1.18,
    "w__purkinje_to_dn_inhibitory_gabaergic": -0.15,
    "I_e__dn_inhibitory_gabaergic": 192.5,
}
CANONICAL_TUS_RECOVERY_TUS_CONFIG = {
    "tus_model": "sonic_biophysical_lookup",
    "tus_surrogate_mode": "pc_bidirectional_lookup",
    "tus_max_pressure_kpa": 200.0,
    "prf_hz": 1000.0,
    "duty_cycle": 0.9,
    "pc_sonic_lookup_path": str(PAPER_RESULTS_ROOT.parent / "PySONIC" / "pc_sonic_biophysical_lookup_v2.csv"),
    "pc_sonic_lookup_forbid_extrapolation": True,
    "pc_sonic_allow_suppressive_candidate_injection": False,
    "pc_sonic_validated_suppression_current_scale": 1.0,
    "pc_sonic_validated_suppression_adapter_mode": "adaptive_hyperpolarizing",
    "pc_sonic_validated_suppression_recovery_current_pA": 0.0,
    "pc_sonic_validated_suppression_negative_phase_fraction": 1.0,
}

# Readback targets restricted to parameters that are expected to exist in the
# canonical SCA/TUS runs. Known absent targets remain outside this set so
# canonical runs can fail only on meaningful override mismatches.
CANONICAL_PAPER_READBACK_TARGETS = {
    "I_e__dn_excitatory_glutamatergic": {"tolerance": 1e-6},
    "I_e__dn_inhibitory_gabaergic": {"tolerance": 1e-6},
    "I_e__purkinje_cell": {"tolerance": 1e-6},
    "I_e__io": {"tolerance": 1e-6},
    "w__purkinje_to_dn_excitatory_glutamatergic": {"tolerance": 1e-6},
    "w__purkinje_to_dn_inhibitory_gabaergic": {"tolerance": 1e-6},
    "w__dn_gabaergic_to_excitatory": {"tolerance": 1e-6},
    "w__dn_rim_excitatory_to_excitatory": {"tolerance": 1e-6},
    "w__io_to_dn_excitatory_glutamatergic": {"tolerance": 1e-6},
    "w__io_to_dn_inhibitory_gabaergic": {"tolerance": 1e-6},
    "rate__background_noise_full": {"tolerance": 1e-6},
    "rate__io_poisson_input_full": {"tolerance": 1e-6},
}

MODULE_SEED_BASE_OFFSETS = {
    "01_health_baseline": 0,
    "02_sca_pathology": 1000,
    "03_tus_on_healthy": 2000,
    "04_sca_tus_recovery": 3000,
    "05_sensitivity": 4000,
    "06_mechanism": 5000,
    "07_spectral_firing": 6000,
}

# Shared population sizes used by canonical paper analyses.
# These sizes come from the scaffold and should remain consistent across
# SpikeStats / comparison tables / PSTH metrics.
KNOWN_POPULATION_SIZES = {
    "Purkinje Cell": 360,
    "DN Excitatory": 225,
    "DN Inhibitory": 149,
    "IO": 112,
}

# Canonical rate policy used in paper-facing summary outputs.
CANONICAL_RATE_POLICY = "population_with_silent_zero_fill"
ACTIVE_WINDOW_RATE_POLICY = "active_window_active_only"
PSTH_RATE_POLICY = CANONICAL_RATE_POLICY

# Metrics whose summary vectors should include zero-padding for silent neurons
# when population-level policy is requested.
ZERO_PAD_POPULATION_METRICS = {
    "mfr_hz",
    "n_spikes",
    "inst_freq_mean_hz",
    "cv2",
    "burst_index",
    "pause_rate_hz",
    "pause_mean_ms",
    "pause_max_ms",
}

# Fallback used only when legacy outputs do not carry PRF metadata.
DEFAULT_TUS_FALLBACK_PRF_HZ = 40.0


def reset_output_dir(path: str) -> None:
    """Remove a generated output directory and recreate it empty."""
    if os.path.isdir(path):
        shutil.rmtree(path)
    os.makedirs(path, exist_ok=True)


def _read_int_env(name: str, default: int, *, minimum: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return int(default)
    value = int(raw)
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


def resolve_repeat_config(module_name: str) -> tuple[int, int]:
    n_runs = _read_int_env(
        "PAPER_RESULTS_N_RUNS",
        DEFAULT_PAPER_RESULTS_N_RUNS,
        minimum=1,
    )
    seed_base = _read_int_env(
        "PAPER_RESULTS_SEED_BASE",
        DEFAULT_PAPER_RESULTS_SEED_BASE,
        minimum=0,
    )
    return n_runs, seed_base + int(MODULE_SEED_BASE_OFFSETS.get(module_name, 0))


def canonical_repeat_h5_paths(data_dir: str, canonical_filename: str) -> list[str]:
    data_path = Path(data_dir)
    repeat_dir = data_path / "repeats"
    stem = Path(canonical_filename).stem
    matches = [str(path) for path in sorted(repeat_dir.glob(f"{stem}__run*.h5"))]
    if matches:
        return matches
    canonical_path = data_path / canonical_filename
    return [str(canonical_path)] if canonical_path.exists() else []


def canonical_h5_paths(project_root: str) -> list[str]:
    root = Path(project_root)
    return [
        str(root / "paper_results" / "data" / "normal" / CANONICAL_NORMAL_H5),
        str(root / "paper_results" / "data" / "sca" / CANONICAL_SCA_H5),
        str(root / "paper_results" / "data" / "tus_sca" / CANONICAL_TUS_H5),
    ]
