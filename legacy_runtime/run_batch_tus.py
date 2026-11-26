"""
Batch NEST simulation runner with optional TUS injection.

Note on NumPy 2.x:
- Some optional BSB plugins (e.g. `bsb_neuron` -> `arborize`) may still reference
  NumPy aliases that are missing in certain NumPy 2.x builds (e.g. `np.float_`).
- The project root provides `sitecustomize.py` to patch these compatibility
  issues early. However, depending on environment variables (e.g.
  PYTHONSAFEPATH) or Python flags, `sitecustomize` may not be auto-imported.

To make runs reproducible, we force-load the local `sitecustomize.py` (if
present) before importing BSB / plugins.
"""

# Runtime compatibility is applied explicitly by dn_sca_tus.simulation.runner.

import os
import glob
import gc
import numpy as np
import shutil
import sys
import json
import math
import hashlib
import h5py
import contextlib
import errno
import logging
import warnings
import argparse
import random
import tempfile
import time
from pathlib import Path
from typing import Iterable, Mapping

from dn_sca_tus.acoustics import load_acoustic_field, sample_acoustic_field
from dn_sca_tus.benchmark.dn_tus_calibration import load_istim_adapter
from dn_sca_tus.stimulation.mechanistic_runtime import (
    CONDUCTANCE_PORTS,
    MechanisticRuntimePlan,
    build_mechanistic_runtime_plan,
)
from dn_sca_tus.stimulation.exposure import resolve_exposure
from dn_sca_tus.stimulation.mechanistic import load_mechanistic_protocol

# --- Import Core Logic from auto_tune ---
from auto_tune import (
    map_gids_by_signature, 
    _apply_param_overrides, 
    load_best_params, 
    DEFAULT_PARAMS,
    PROJECT_DIR as TUNING_PROJECT_DIR,
    BEST_PARAMS_FILE,
)
from paper_results._manifest import append_manifest_entry, current_session_id
from paper_results._repeat import repeat_h5_path
from paper_results._run_context import run_in_paper_results_context
from pc_bidirectional_surrogate import (
    build_default_pc_bidirectional_table,
    evaluate_pc_bidirectional_response,
    response_to_metadata,
)


def _replace_cross_device_safe(source, destination):
    try:
        os.replace(source, destination)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, staged = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    os.close(fd)
    try:
        shutil.copy2(source, staged)
        os.replace(staged, destination)
        os.remove(source)
    finally:
        if os.path.exists(staged):
            os.remove(staged)
from pc_sonic_biophysical_lookup import (
    DEFAULT_PC_SONIC_LOOKUP_CSV,
    DEFAULT_PC_SONIC_LOOKUP_MANIFEST,
    build_pc_nest_transfer_waveform,
    load_pc_sonic_lookup_table,
    lookup_pc_sonic_response,
    response_to_metadata as pc_lookup_response_to_metadata,
    waveform_to_metadata as pc_lookup_waveform_to_metadata,
)
from sonic_calibration import apply_calibration_to_config
from tus_mechanisms import (
    VALID_TUS_MODELS,
    VALID_TUS_SURROGATE_MODES,
    assert_target_consistency,
    build_sonic_surrogate_profiles,
    build_tus_model_spec,
    build_tus_metadata_audit,
    normalize_tus_model,
    normalize_tus_mode,
    resolve_effective_targets,
)

# =========================================================
# 兼容 Windows 控制台编码（尤其是 cp936/gbk）：
# - 本脚本含有少量 emoji 输出，在某些终端会触发 UnicodeEncodeError
# - 这里强制将 stdout/stderr 切换为 UTF-8，并用 replace 避免崩溃
# =========================================================
def _force_utf8_stdio():
    for _s in (getattr(sys, "stdout", None), getattr(sys, "stderr", None)):
        try:
            if _s is not None and hasattr(_s, "reconfigure"):
                _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_force_utf8_stdio()

# =========================================================
# 控制“无用输出”的开关
# - 默认静默：隐藏 NEST banner、NESTML/CMake 编译过程的噪音、以及一些已知的兼容性警告
# - 需要完整日志时：export CEREB_VERBOSE=1
# =========================================================
_VERBOSE = True   # Enable logging by default for debugging


@contextlib.contextmanager
def _suppress_fds(enabled: bool = True):
    """
    静默 stdout/stderr（含子进程输出，通常可覆盖 NESTML/CMake 的噪音）。
    仅用于“已知不影响结果但非常吵”的阶段；失败时建议打开 CEREB_VERBOSE=1 重跑。
    """
    if not enabled:
        yield
        return
    import os as _os

    devnull = _os.open(_os.devnull, _os.O_WRONLY)
    old_out = _os.dup(1)
    old_err = _os.dup(2)
    try:
        _os.dup2(devnull, 1)
        _os.dup2(devnull, 2)
        yield
    finally:
        try:
            _os.dup2(old_out, 1)
            _os.dup2(old_err, 2)
        finally:
            _os.close(old_out)
            _os.close(old_err)
            _os.close(devnull)


def _import_nest_quiet():
    # NEST 3.8 在 import 时会打印 banner；默认静默
    with _suppress_fds(enabled=not _VERBOSE):
        import nest  # type: ignore

    return nest


def _candidate_cerebmodule_paths() -> list[str]:
    """Return local NEST extension candidates without changing model settings."""
    candidates = []
    env_path = os.getenv("DNSCA_CEREBMODULE_PATH")
    if env_path:
        candidates.append(env_path)
    candidates.extend(
        [
            str(Path(__file__).resolve().parents[1] / "assets" / "nest_module" / "cerebmodule.so"),
        ]
    )
    out = []
    seen = set()
    for candidate in candidates:
        resolved = os.path.abspath(os.path.expanduser(str(candidate)))
        if resolved not in seen and os.path.exists(resolved):
            seen.add(resolved)
            out.append(resolved)
    return out


def _resolve_nest_module_name(module_name: str) -> str:
    if module_name == "cerebmodule":
        paths = _candidate_cerebmodule_paths()
        if paths:
            return paths[0]
    return module_name


def _patch_nest_module_install(nest_instance) -> None:
    """Resolve the local cerebmodule path for BSB-NEST YAML module loading."""
    if getattr(nest_instance, "_dn_sca_cerebmodule_install_patched", False):
        return
    original_install = nest_instance.Install

    def _install_resolved(module_name, *args, **kwargs):  # type: ignore[no-untyped-def]
        return original_install(_resolve_nest_module_name(str(module_name)), *args, **kwargs)

    try:
        nest_instance.Install = _install_resolved
        nest_instance._dn_sca_cerebmodule_install_patched = True
    except AttributeError:
        # NEST 3.9 protects module attributes. In that case we rely on the
        # simulation config module list being rewritten to absolute .so paths.
        return


def _preload_local_nest_modules(nest_instance) -> list[str]:
    """Load local NEST extension .so files before BSB scaffold boot."""
    try:
        nest_instance.GetDefaults("eglif_cond_alpha_multisyn_ca")
        return ["cerebmodule_already_available"]
    except Exception:
        pass
    loaded: list[str] = []
    for module_path in _candidate_cerebmodule_paths():
        try:
            nest_instance.Install(module_path)
            loaded.append(module_path)
        except Exception as exc:
            message = str(exc)
            if "loaded already" in message or "already loaded" in message:
                loaded.append(module_path)
                continue
            raise RuntimeError(
                f"Failed to preload local NEST module {module_path}: {exc}"
            ) from exc
    return loaded


def _patch_sim_config_modules(sim_config) -> list[str]:
    """Replace known local NEST module names with absolute .so paths."""
    if sim_config is None:
        return []
    try:
        modules = list(getattr(sim_config, "modules", []) or [])
    except Exception:
        try:
            modules = list(sim_config.get("modules", []) or [])
        except Exception:
            modules = []
    resolved = [
        _resolve_nest_module_name(str(module))
        for module in modules
        if Path(str(module)).stem != "cerebmodule"
    ]
    try:
        sim_config.modules = resolved
        return resolved
    except Exception:
        try:
            sim_config["modules"] = resolved
            return resolved
        except Exception:
            return resolved

# =========================================================
# 1. TUS 刺激参数配置（pressure-domain canonical 版）
# Nature-review guardrail:
# this runner injects a single-cell-calibrated SONIC/NICE surrogate current
# through I_stim. It does not solve sonophore, cavitation, or
# mechanosensitive-channel dynamics inside the BSB/NEST network.
# =========================================================
TUS_CONFIG = {
    "yaml_config": "dentate_nucleus_20260108SCA.yaml",
    "search_pattern": "*.hdf5",
    # =========================================================
    # TUS 开关（默认关闭）
    # - tus_enabled=False: 仅运行 nest_basal_activity（不注入任何 step_current_generator）
    # - tus_enabled=True: 运行 basal + 注入 TUS 等效声压波形
    # =========================================================
    "tus_enabled": True,
    # =========================================================
    # 当 tus_enabled=True 时，只对“选定的 hdf5”进行刺激/仿真：
    # - None: 若目录下只有 1 个 *.hdf5，则自动选它；若多于 1 个则 fail-fast
    # - str: 指定一个 hdf5 文件路径/文件名（相对或绝对均可）
    # 也可以在命令行用 --hdf5 指定（优先级更高）
    # =========================================================
    "selected_hdf5": None,

    # 输出分流（避免 basal-only 与 tus 结果混淆）
    "output_dir_tus": "results/tus",
    "output_filename_tus": "tus_dn_electrophys051000.h5",
    "output_dir_basal": "results/normal",
    # basal-only 模式下，强烈建议使用 auto（否则批处理多个 hdf5 会覆盖同一个输出文件）
    # - "auto": 输出名 = <输入hdf5文件名(去掉扩展名)>.h5
    # - 也可指定固定文件名（不推荐用于批处理多个 hdf5）
    "output_filename_basal": "auto",
    "n_runs": 1,
    "seed_base": 0,

    # --- 声学参数（canonical paper mode） ---
    "carrier_freq_hz": 500000.0,  # 500 kHz
    "tus_model": "sonic_biophysical_lookup",
    "tus_surrogate_mode": "pc_bidirectional_lookup",
    "dn_tus_protocol_path": None,
    "mechanistic_protocol_path": None,
    "mechanistic_evidence_mode": "hypothesis-only",
    "mechanistic_dt_ms": 1.0,
    "pc_bidirectional_response_enabled": True,
    "pc_bidirectional_response_table": None,
    "pc_sonic_lookup_path": str(DEFAULT_PC_SONIC_LOOKUP_CSV),
    "pc_sonic_lookup_manifest_path": str(DEFAULT_PC_SONIC_LOOKUP_MANIFEST),
    "pc_sonic_lookup_forbid_extrapolation": True,
    "pc_sonic_allow_suppressive_candidate_injection": False,
    "pc_sonic_validated_suppression_current_scale": 1.0,
    "pc_sonic_validated_suppression_adapter_mode": "adaptive_hyperpolarizing",
    "pc_sonic_validated_suppression_recovery_current_pA": 0.0,
    "pc_sonic_validated_suppression_negative_phase_fraction": 1.0,
    "sonic_sonophore_radius_nm": 32.0,
    # Phase-3: gains are recalibrated at runtime from local PySONIC tables.
    "sonic_pc_gain_pA_per_kpa": 0.0,
    "sonic_dn_gain_pA_per_kpa": 0.00,
    "sonic_pc_bias_pA": 0.0,
    "sonic_dn_bias_pA": 0.0,
    "sonic_calibration_source": "pending runtime PySONIC single-cell surrogate calibration",

    # --- 脉冲与时序 ---
    "pulse_mode": True,
    # 使用 30% 占空比，与当前 SONIC surrogate 标定条件保持一致。
    "duty_cycle": 0.3,
    "prf_hz": 1000.0,
    
    # --- 聚焦策略 ---
    # 改用 Target 模式，由机制模式解析出的有效靶点决定几何中心。
    "focus_mode": "Target", # Manual, Global, Target
    "focus_target_types": None,
    
    # [新增] 手动指定焦点 (如果非空，则覆盖自动计算)
    "manual_focus_center": None,

    "stim_start": 800.0,
    "stim_stop": 1200.0,
    "sim_duration": 1500.0,

    # --- 声学到 surrogate 的映射参数 ---
    # 这里的压力是空间声场的等效幅值 (kPa)，随后会映射到 I_stim surrogate current。
    "tus_max_pressure_kpa": 200.0,
    # 低于该值的细胞不再连接 surrogate waveform，以减少无效 step_current_generator 数量。
    "nice_p_thresh_kpa": 10.0,
    
    # 基础权重 (Base Weight)
    # "channel_conductance_weight": 2.0, # Removed
    
    # 空间参数（各向异性波束）
    # 采用更接近低频聚焦超声的轴向长、横向短焦域，避免人为的“超窄轴向裁切”。
    "beam_fwhm_lateral_um": 2500.0,  # 横向宽度 (2.5 mm)
    "beam_fwhm_axial_um": 8000.0,    # 轴向宽度 (8 mm)

    # 仿真分箱
    "pressure_bin_step_kpa": 5.0,
    # Legacy mainline uses bin midpoint for every pressure bin. Exploratory
    # ablations may use actual_mean to avoid bin-edge amplitude inflation.
    "pressure_bin_amplitude_mode": "bin_midpoint",  # bin_midpoint, actual_mean

    # =========================================================
    # TUS 参数切换速度（窗口内“临时切参”的数值策略）
    # - tus_param_ramp_ms: 目标参数从 basal -> target 的切换时长（ms）
    # - tus_param_step_ms: 每次 SetStatus + Simulate 的步长（ms）
    #
    # 说明：
    # - 超声门控更像“快速开关”，默认使用 1–5ms 的快速 ramp
    # - step_ms 若过大，会让 ramp 形同虚设；若小于 NEST resolution，会被量化
    # =========================================================
    "tus_param_ramp_ms": 5.0,
    "tus_param_step_ms": None,  # None => 自动对齐到当前 NEST resolution
    
    # "receptor_id": 0 # Removed
    # Parameter override readback validation:
    # - False: keep legacy behavior (no readback verification)
    # - True: verify expected vs actual values after overrides
    "readback_validate_overrides": True,
    # Optional target spec for readback. If None, auto_tune defaults are used.
    "readback_validation_targets": None,
    # Strict mode: fail fast if readback has warn/missing items.
    "readback_validation_require_clean": False,
    "params_json_path": None,
    # Optional disease/base condition overrides applied before any TUS overlay.
    # These are part of the paired baseline scaffold/parameter state and must
    # not be interpreted as TUS network-calibration overlay.
    "base_pathology_overrides": None,
    "base_pathology_label": "",
    "module_name": "run_batch_tus",
}


def _validated_int_config(name: str, default: int, *, minimum: int = 0) -> int:
    value = TUS_CONFIG.get(name, default)
    try:
        parsed = int(value)
    except Exception as exc:
        raise ValueError(f"{name} must be an integer, got {value!r}") from exc
    if parsed < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {parsed}")
    return parsed


def _sanitize_json_payload(value):
    if isinstance(value, dict):
        return {str(k): _sanitize_json_payload(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_json_payload(v) for v in value]
    if isinstance(value, np.floating):
        value = float(value)
    elif isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value


def _json_dumps_safe(value) -> str:
    return json.dumps(
        _sanitize_json_payload(value),
        ensure_ascii=False,
        allow_nan=False,
    )


def _repeat_output_path(canonical_output_path: str, run_index: int) -> str:
    return repeat_h5_path(
        os.path.dirname(canonical_output_path),
        os.path.basename(canonical_output_path),
        run_index,
    )


def _resolve_params_json_path(path_value) -> str:
    raw = str(path_value or "").strip()
    if not raw:
        return str(BEST_PARAMS_FILE)
    if os.path.isabs(raw):
        return raw
    return os.path.abspath(os.path.join(str(TUNING_PROJECT_DIR), raw))


def _load_parameter_payload() -> tuple[dict | None, str]:
    params_json_path = TUS_CONFIG.get("params_json_path")
    if params_json_path:
        resolved = _resolve_params_json_path(params_json_path)
        with open(resolved, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict):
            raise TypeError(f"Parameter payload must be a JSON object: {resolved}")
        return payload, resolved
    return load_best_params(), str(BEST_PARAMS_FILE)


def _v2_cell_types(path: str) -> set[str] | None:
    try:
        with h5py.File(path, "r") as handle:
            placement = handle.get("placement")
            if placement is not None and "dn_inhibitory_nucleo_olivary" in placement:
                return {
                    "dn_excitatory_glutamatergic",
                    "dn_inhibitory_nucleo_olivary",
                    "dn_inhibitory_local",
                    "purkinje_cell",
                    "io",
                    "mossy_fibers",
                }
    except Exception:
        pass
    return None


def _safe_sha256_file(path: str) -> str | None:
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except Exception:
        return None


def _seed_pair(seed_base: int, file_index: int, run_index: int) -> tuple[int, int]:
    ordinal = file_index * 1000 + (run_index - 1) * 2
    seed_python = int(seed_base + ordinal)
    seed_nest = int(seed_python + 1)
    return seed_python, seed_nest


def _is_sca_like_input(hdf5_file: str) -> bool:
    """Resolve SCA mode without treating the word 'scaffold' as SCA."""
    mode = str(os.environ.get("DN_SCA_MODE", "")).strip().lower()
    if mode in {"1", "true", "yes", "y", "sca", "sca_like", "pathology"}:
        return True
    if mode in {"0", "false", "no", "n", "normal", "healthy"}:
        return False
    stem = os.path.splitext(os.path.basename(str(hdf5_file)))[0].lower()
    tokens = [part for part in stem.replace("-", "_").split("_") if part]
    return "sca" in tokens or stem.endswith("sca")


def _set_python_seeds(seed_python: int) -> None:
    random.seed(seed_python)
    np.random.seed(seed_python)


def _apply_simulation_seed(sim_config, seed_value: int) -> bool:
    """
    Propagate the per-run seed into the BSB simulation config itself.

    The canonical YAML templates carry a fixed `seed: 1234`. If we only update
    the NEST kernel RNG but leave `sim_config.seed` untouched, repeated runs can
    remain byte-identical at the recorder level despite distinct metadata seeds.
    """
    applied = False
    seed_int = int(seed_value)
    if hasattr(sim_config, "seed"):
        try:
            setattr(sim_config, "seed", seed_int)
            applied = True
        except Exception:
            pass
    try:
        sim_config["seed"] = seed_int
        applied = True
    except Exception:
        pass
    return applied


def _wait_for_h5_ready(path: str, *, timeout_s: float = 30.0) -> None:
    deadline = time.time() + float(timeout_s)
    last_error: Exception | None = None
    while time.time() < deadline:
        if os.path.exists(path):
            try:
                with h5py.File(path, "r"):
                    return
            except Exception as exc:
                last_error = exc
        time.sleep(0.2)
    raise RuntimeError(f"H5 output not ready after {timeout_s:.1f}s: {path}; last_error={last_error}")

def estimate_acoustic_indices(
    peak_pressure_kpa: float,
    duty_cycle: float,
    carrier_freq_hz: float,
    *,
    rho_c_kg_m2_s: float = 1.5e6,
) -> dict[str, float]:
    """
    Return simple water-load acoustic indices for metadata only.
    These are bookkeeping estimates, not a substitute for skull-corrected
    acoustic simulation.
    """
    peak_pressure_kpa = max(0.0, float(peak_pressure_kpa))
    duty_cycle = max(0.0, min(1.0, float(duty_cycle)))
    carrier_freq_hz = max(0.0, float(carrier_freq_hz))

    peak_pressure_pa = peak_pressure_kpa * 1000.0
    i_sppa_w_m2 = (peak_pressure_pa ** 2) / (2.0 * rho_c_kg_m2_s) if peak_pressure_pa > 0.0 else 0.0
    i_sppa_w_cm2 = i_sppa_w_m2 / 1.0e4
    i_spta_w_cm2 = i_sppa_w_cm2 * duty_cycle

    carrier_freq_mhz = carrier_freq_hz / 1.0e6
    mi = (peak_pressure_kpa / 1000.0) / math.sqrt(carrier_freq_mhz) if carrier_freq_mhz > 0.0 else float("nan")
    return {
        "carrier_freq_hz": carrier_freq_hz,
        "carrier_freq_mhz": carrier_freq_mhz,
        "mi_estimate": mi,
        "i_sppa_water_est_w_cm2": i_sppa_w_cm2,
        "i_spta_water_est_w_cm2": i_spta_w_cm2,
    }

def calculate_ellipsoidal_pressure(positions, center, max_pressure, fwhm_lat, fwhm_ax):
    """
    计算空间声压分布 (kPa) - 各项异性高斯波束 (雪茄型)
    假设 Y 轴是深度方向 (Axial)，X/Z 是横向 (Lateral)
    """
    if len(positions) == 0:
        return np.array([])

    deltas = positions - center
    
    # 横向距离平方 (X^2 + Z^2)
    r_sq_lat = deltas[:, 0]**2 + deltas[:, 2]**2
    # 轴向距离平方 (Y^2)
    r_sq_ax = deltas[:, 1]**2

    sigma_lat = fwhm_lat / 2.355
    sigma_ax = fwhm_ax / 2.355
    
    # 椭球高斯分布
    exponent = -(r_sq_lat / (2 * sigma_lat**2) + r_sq_ax / (2 * sigma_ax**2))
    pressures = max_pressure * np.exp(exponent)
    return pressures


TUS_POSITION_SOURCE_REAL_HDF5 = "real_hdf5_placement"
TUS_GID_POSITION_ALIGNMENT = "cell_type_order_index"


def _hdf5_chunk_sort_key(name: str) -> tuple[int, int | str]:
    text = str(name)
    try:
        return (0, int(text))
    except Exception:
        return (1, text)


def _position_summary(positions: np.ndarray) -> dict[str, object]:
    arr = np.asarray(positions, dtype=float)
    if arr.ndim != 2 or arr.shape[1] != 3:
        raise ValueError(f"positions must have shape (n, 3), got {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("positions contain non-finite values")
    if arr.shape[0] == 0:
        return {
            "count": 0,
            "min_um": [0.0, 0.0, 0.0],
            "max_um": [0.0, 0.0, 0.0],
            "mean_um": [0.0, 0.0, 0.0],
        }
    return {
        "count": int(arr.shape[0]),
        "min_um": [float(v) for v in np.min(arr, axis=0)],
        "max_um": [float(v) for v in np.max(arr, axis=0)],
        "mean_um": [float(v) for v in np.mean(arr, axis=0)],
    }


def load_hdf5_placement_positions(
    hdf5_file: str,
    expected_types: Iterable[str] | None = None,
) -> dict[str, np.ndarray]:
    """
    Read cell soma positions from the BSB HDF5 placement tree.

    The TUS spatial field is a construction-level input. Missing placement data
    must therefore fail fast rather than falling back to synthetic coordinates.
    Positions are concatenated in deterministic HDF5 chunk-key order.
    """
    expected = {str(item) for item in (expected_types or []) if str(item)}
    positions_by_type: dict[str, np.ndarray] = {}
    with h5py.File(hdf5_file, "r", locking=False) as handle:
        if "placement" not in handle:
            raise RuntimeError(f"HDF5 scaffold has no placement group: {hdf5_file}")
        placement = handle["placement"]
        cell_types = sorted(expected or set(placement.keys()))
        missing = [cell_type for cell_type in cell_types if cell_type not in placement]
        if missing:
            raise RuntimeError(
                "HDF5 placement missing required cell types: " + ", ".join(missing)
            )
        for cell_type in cell_types:
            group = placement[cell_type]
            chunks: list[np.ndarray] = []
            if "position" in group and isinstance(group["position"], h5py.Dataset):
                chunks.append(np.asarray(group["position"][:], dtype=float))
            else:
                for chunk_name in sorted(group.keys(), key=_hdf5_chunk_sort_key):
                    chunk = group[chunk_name]
                    if isinstance(chunk, h5py.Group) and "position" in chunk:
                        chunks.append(np.asarray(chunk["position"][:], dtype=float))
            if not chunks:
                raise RuntimeError(f"No placement/*/position datasets for {cell_type}")
            arr = np.concatenate(chunks, axis=0)
            if arr.ndim != 2 or arr.shape[1] != 3:
                raise RuntimeError(
                    f"Placement positions for {cell_type} must have shape (n, 3), got {arr.shape}"
                )
            if not np.all(np.isfinite(arr)):
                raise RuntimeError(f"Placement positions for {cell_type} contain non-finite values")
            positions_by_type[cell_type] = arr
    return positions_by_type


def validate_tus_position_gid_alignment(
    placement_positions_by_type: dict[str, np.ndarray],
    type_to_gids: dict[str, Iterable[int]],
    *,
    skip_types: Iterable[str] = ("mossy_fibers",),
) -> dict[str, dict[str, object]]:
    """Require one real placement coordinate for each NEST GID used by TUS."""
    skipped = {str(item) for item in skip_types}
    summary: dict[str, dict[str, object]] = {}
    for cell_type, gids_iter in type_to_gids.items():
        if cell_type in skipped:
            continue
        gids = list(gids_iter or [])
        if not gids:
            continue
        if cell_type not in placement_positions_by_type:
            raise RuntimeError(f"Missing real HDF5 placement for {cell_type}")
        positions = np.asarray(placement_positions_by_type[cell_type], dtype=float)
        if positions.ndim != 2 or positions.shape[1] != 3:
            raise RuntimeError(
                f"Real HDF5 placement for {cell_type} must have shape (n, 3), got {positions.shape}"
            )
        if positions.shape[0] != len(gids):
            raise RuntimeError(
                f"GID/placement count mismatch for {cell_type}: gids={len(gids)}, "
                f"positions={positions.shape[0]}"
            )
        if not np.all(np.isfinite(positions)):
            raise RuntimeError(f"Real HDF5 placement for {cell_type} contains non-finite values")
        gid_values = [int(g) for g in gids]
        summary[cell_type] = {
            "n_gids": int(len(gid_values)),
            "n_positions": int(positions.shape[0]),
            "gid_min": int(min(gid_values)),
            "gid_max": int(max(gid_values)),
            "alignment_strategy": TUS_GID_POSITION_ALIGNMENT,
            "position_source": TUS_POSITION_SOURCE_REAL_HDF5,
        }
    if not summary:
        raise RuntimeError("No non-empty cell types available for TUS placement/GID alignment")
    return summary


def resolve_tus_intervention_label(config: dict[str, object], tus_enabled: bool) -> tuple[str, str, bool]:
    """Classify whether a run is TUS-only stimulation or TUS plus network calibration."""
    if not tus_enabled:
        return "basal_only", "No TUS surrogate current; basal network simulation.", False
    overrides = config.get("sim_param_overrides") or {}
    if not isinstance(overrides, dict):
        raise TypeError("sim_param_overrides must be a dict when resolving TUS intervention label")
    explicit = str(config.get("tus_intervention_label") or "").strip()
    has_overlay = bool(overrides)
    healthy_scope = str(config.get("condition_scope") or "").strip() == "tus_healthy"
    expected = (
        "sca_tus_calibrated_overlay"
        if has_overlay
        else "healthy_tus_stim_only"
        if healthy_scope
        else "sca_tus_stim_only"
    )
    if explicit and explicit != expected:
        raise ValueError(
            f"tus_intervention_label={explicit!r} conflicts with sim_param_overrides "
            f"presence; expected {expected!r}"
        )
    if has_overlay:
        return (
            "sca_tus_calibrated_overlay",
            "TUS surrogate current plus explicit network calibration/guardrail overrides; not TUS-only recovery evidence.",
            True,
        )
    if healthy_scope:
        return (
            "healthy_tus_stim_only",
            "Healthy scaffold plus TUS surrogate current; no explicit network calibration overrides.",
            False,
        )
    return (
        "sca_tus_stim_only",
        "TUS surrogate current only; no explicit network calibration overrides.",
        False,
    )

# Core function generate_spike_times_for_pulse removed as it is replaced by step_current_generator logic


# --- MPI Patch ---
class DummyCommunicator:
    def Get_rank(self): return 0

    def Get_size(self): return 1

    def Barrier(self): pass

    def get_rank(self): return self.Get_rank()

    def get_size(self): return self.Get_size()

    def barrier(self): return self.Barrier()


def _patch_bsb_runtime_compat() -> None:
    """
    Normalize local BSB/BSB-NEST runtime quirks before importing storage or
    simulation adapters. This keeps execution scripts independent of whether
    the active environment exposes BSB symbols lazily or uses NumPy 1.x/2.x
    compatibility shims.
    """
    try:
        import numpy as _np
        import numpy.typing as _np_typing

        if not hasattr(_np, "typing"):
            _np.typing = _np_typing  # type: ignore[attr-defined]
    except Exception:
        pass

    try:
        import bsb as _bsb  # type: ignore
        import bsb.core as _bsb_core  # type: ignore

        for _name in ("Scaffold", "from_storage", "Configuration"):
            if not hasattr(_bsb, _name) and hasattr(_bsb_core, _name):
                setattr(_bsb, _name, getattr(_bsb_core, _name))
    except Exception:
        pass


def _patch_bsb_mpi4py_single_rank_storage() -> None:
    """
    BSB-HDF5 6.x expects lower-case MPI communicator methods, while mpi4py
    exposes Get_size/Get_rank. Patch the mocked single-rank controller locally
    so from_storage works without modifying site-packages.
    """
    try:
        import bsb.services.mpilock as _bsb_mpilock  # type: ignore
    except Exception:
        return
    controller = getattr(_bsb_mpilock, "MockedWindowController", None)
    if controller is None or getattr(controller, "_dn_sca_mpi4py_adapter_patched", False):
        return
    original_init = controller.__init__

    def _init_accept_mpi4py(self, comm=None, master=0):  # type: ignore[no-untyped-def]
        if comm is not None and not hasattr(comm, "get_size") and hasattr(comm, "Get_size"):
            class _CommAdapter:
                def __init__(self, wrapped):
                    self._wrapped = wrapped

                def get_size(self):
                    return self._wrapped.Get_size()

                def get_rank(self):
                    return self._wrapped.Get_rank()

                def barrier(self):
                    barrier = getattr(self._wrapped, "Barrier", None)
                    return barrier() if barrier is not None else None

            comm = _CommAdapter(comm)
        return original_init(self, comm=comm, master=master)

    controller.__init__ = _init_accept_mpi4py
    controller._dn_sca_mpi4py_adapter_patched = True


def get_cell_radius(scaffold, type_name):
    # 直接从 YAML 结构中读取 radius
    try:
        return scaffold.cell_types[type_name].spatial.radius
    except:
        # 默认值，防止报错
        return 5.0


def _load_dn_tus_adapters(config, expected_targets):
    raw_paths = config.get("dn_adapter_paths")
    if not isinstance(raw_paths, dict) or set(raw_paths) != set(expected_targets):
        raise ValueError(
            "dn_adapter_paths must contain exactly the three independent DN cell types"
        )
    evidence_mode = str(config.get("dn_tus_evidence_mode", "formal"))
    allow_hypothesis_only = evidence_mode == "hypothesis_only"
    adapters = {
        cell_type: load_istim_adapter(path, allow_hypothesis_only=allow_hypothesis_only)
        for cell_type, path in raw_paths.items()
    }
    if len({str(Path(path).resolve()) for path in raw_paths.values()}) != len(raw_paths):
        raise ValueError("DN cell types must not share one adapter asset")
    protocol_id = str(config.get("dn_tus_protocol_id", ""))
    baseline_state_id = str(config.get("dn_tus_baseline_state_id", ""))
    protocol_kind = str(config.get("dn_tus_expected_direction", ""))
    windows = dict(config.get("dn_tus_windows_ms") or {})
    for cell_type, adapter_payload in adapters.items():
        if adapter_payload["cell_type"] != cell_type:
            raise ValueError(f"DN adapter cell_type mismatch for {cell_type}")
        if allow_hypothesis_only:
            if adapter_payload.get("protocol_kind") != protocol_kind:
                raise ValueError(f"DN adapter protocol_kind mismatch for {cell_type}")
            adapter_payload["protocol_id"] = protocol_id
            adapter_payload["time_windows_ms"] = {
                **windows,
                "post_decay_tau_ms": float(adapter_payload.get("post_decay_tau_ms", 0.0)),
            }
        elif adapter_payload["protocol_id"] != protocol_id:
            raise ValueError(f"DN adapter protocol_id mismatch for {cell_type}")
        if adapter_payload["baseline_state_id"] != baseline_state_id:
            raise ValueError(f"DN adapter baseline_state_id mismatch for {cell_type}")
    return adapters


def _dn_adapter_current(adapter_payload, pressure_kpa, field_name):
    pressures = np.asarray(adapter_payload["pressure_points_kpa"], dtype=float)
    values = np.asarray(adapter_payload[field_name], dtype=float)
    if pressures.size < 2:
        raise ValueError(
            f"Formal DN adapter requires at least two pressure points: {adapter_payload['cell_type']}"
        )
    if pressure_kpa < pressures[0] or pressure_kpa > pressures[-1]:
        raise ValueError(
            f"Local pressure {pressure_kpa:.6g} kPa is outside adapter hull "
            f"[{pressures[0]:.6g}, {pressures[-1]:.6g}] for {adapter_payload['cell_type']}"
        )
    return float(np.interp(float(pressure_kpa), pressures, values))


def _dn_adapter_waveform(adapter_payload, pressure_kpa, resolution_ms):
    during_current = _dn_adapter_current(adapter_payload, pressure_kpa, "during_current_pA")
    post_values = adapter_payload.get("post_current_pA")
    post_current = (
        _dn_adapter_current(adapter_payload, pressure_kpa, "post_current_pA")
        if post_values
        else 0.0
    )
    windows = adapter_payload.get("time_windows_ms") or {}
    during_start, during_stop = map(float, windows.get("during", []))
    post_start, post_stop = map(float, windows.get("post", []))
    tau_ms = float(windows.get("post_decay_tau_ms", 0.0))
    if during_start >= during_stop or post_start < during_stop or post_start >= post_stop:
        raise ValueError("DN adapter time windows must be ordered pre/during/post windows")

    def quantize(value):
        return float(round(float(value) / float(resolution_ms)) * float(resolution_ms))

    times = [quantize(during_start), quantize(during_stop)]
    values = [during_current, post_current]
    if abs(post_current) > 1.0e-12 and tau_ms > 0:
        for time_ms in np.linspace(post_start, post_stop, 17)[1:]:
            quantized = quantize(time_ms)
            if quantized <= times[-1]:
                continue
            values.append(float(post_current * np.exp(-(time_ms - post_start) / tau_ms)))
            times.append(quantized)
    final_time = quantize(post_stop)
    if final_time <= times[-1]:
        final_time = times[-1] + float(resolution_ms)
    times.append(final_time)
    values.append(0.0)
    return {
        "amplitude_times_ms": times,
        "amplitude_values_pA": values,
        "during_current_pA": during_current,
        "post_current_pA": post_current,
        "post_decay_tau_ms": tau_ms,
        "stop_ms": final_time,
    }


MECHANISTIC_DN_CELL_TYPES = (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
)
MECHANISTIC_NEST_MODEL = "eglif_cond_alpha_multisyn_ca_dn_tus"
DEFAULT_NORMAL_V2_CANONICAL_SCAFFOLD = (
    Path(__file__).resolve().parents[1]
    / "assets"
    / "scaffolds"
    / "dentate_nucleus_normal_v2.hdf5"
)


def _mechanistic_protocol_path(config: Mapping[str, object]) -> str:
    for key in (
        "dn_tus_protocol_path",
        "mechanistic_protocol_path",
        "stimulation_config",
        "protocol_asset",
    ):
        value = config.get(key)
        if value:
            return str(value)
    raise ValueError(
        "dn_mechanistic_conductance requires dn_tus_protocol_path "
        "(or mechanistic_protocol_path/stimulation_config/protocol_asset)."
    )


def validate_mechanistic_runtime_scaffold_path(path: str | Path) -> Path:
    """Require the simulation runner's materialized run-local scaffold copy."""
    resolved = Path(path).expanduser().resolve()
    assets_scaffolds = DEFAULT_NORMAL_V2_CANONICAL_SCAFFOLD.parent.resolve()
    if resolved == DEFAULT_NORMAL_V2_CANONICAL_SCAFFOLD.resolve() or assets_scaffolds in resolved.parents:
        raise RuntimeError(
            "Mechanistic TUS refuses to open a canonical scaffold under assets/scaffolds; "
            "use the materialized run_dir/data/input_scaffold.hdf5 copy."
        )
    if resolved.name != "input_scaffold.hdf5" or resolved.parent.name != "data":
        raise RuntimeError(
            "Mechanistic TUS requires a run-local path ending in "
            "data/input_scaffold.hdf5."
        )
    return resolved


def canonical_scaffold_hash_guard(config: Mapping[str, object]) -> tuple[Path, str]:
    canonical_path = Path(
        str(config.get("normal_v2_canonical_scaffold_path") or DEFAULT_NORMAL_V2_CANONICAL_SCAFFOLD)
    ).expanduser().resolve()
    if not canonical_path.is_file():
        raise FileNotFoundError(f"Canonical normal V2 scaffold is missing: {canonical_path}")
    return canonical_path, _safe_sha256_file(str(canonical_path)) or ""


def verify_canonical_scaffold_hash(canonical_path: Path, expected_sha256: str) -> str:
    observed = _safe_sha256_file(str(canonical_path)) or ""
    if not expected_sha256 or observed != expected_sha256:
        raise RuntimeError(
            "Canonical normal V2 scaffold changed during mechanistic runtime: "
            f"path={canonical_path}, expected={expected_sha256}, observed={observed}"
        )
    return observed


def configure_mechanistic_dn_models(sim_config) -> dict[str, str]:
    """Switch only the three normal-V2 DN populations before adapter.prepare."""
    cell_models = getattr(sim_config, "cell_models", None)
    if cell_models is None:
        try:
            cell_models = sim_config["cell_models"]
        except Exception as exc:
            raise RuntimeError("Simulation config does not expose cell_models") from exc

    switched: dict[str, str] = {}
    for cell_type in MECHANISTIC_DN_CELL_TYPES:
        try:
            entry = cell_models[cell_type]
        except Exception as exc:
            raise RuntimeError(
                f"Mechanistic DN runtime requires cell model {cell_type!r}"
            ) from exc
        previous = getattr(entry, "model", None)
        if previous is None and isinstance(entry, Mapping):
            previous = entry.get("model")
        if not previous:
            raise RuntimeError(f"Cell model {cell_type!r} has no NEST model name")
        if hasattr(entry, "model"):
            entry.model = MECHANISTIC_NEST_MODEL
        else:
            entry["model"] = MECHANISTIC_NEST_MODEL
        switched[cell_type] = str(previous)
    return switched


def configure_simulation_duration(sim_config, duration_ms: float) -> dict[str, float]:
    """Extend baseline sources through the complete pre/during/post protocol."""
    duration = float(duration_ms)
    if not np.isfinite(duration) or duration <= 0.0:
        raise ValueError("Simulation duration must be finite and positive")
    if hasattr(sim_config, "duration"):
        sim_config.duration = duration
    else:
        sim_config["duration"] = duration
    devices = getattr(sim_config, "devices", None)
    if devices is None:
        devices = sim_config["devices"]
    extended: dict[str, float] = {}
    for name, device in devices.items():
        current_stop = getattr(device, "stop", None)
        if current_stop is None and isinstance(device, Mapping):
            current_stop = device.get("stop")
        if current_stop is None:
            continue
        if hasattr(device, "stop"):
            device.stop = duration
        else:
            device["stop"] = duration
        extended[str(name)] = duration
    return extended


def _compressed_step_payload(times_ms, values, *, resolution_ms: float) -> tuple[list[float], list[float]]:
    times = np.asarray(times_ms, dtype=float)
    amplitudes = np.asarray(values, dtype=float)
    if times.ndim != 1 or amplitudes.ndim != 1 or times.size != amplitudes.size:
        raise ValueError("Mechanistic transport times and values must be equal-length vectors")
    if times.size == 0 or not np.all(np.isfinite(times)) or not np.all(np.isfinite(amplitudes)):
        raise ValueError("Mechanistic transport contains empty or non-finite values")
    if np.any(np.diff(times) <= 0.0):
        raise ValueError("Mechanistic transport times must be strictly increasing")
    if np.any(amplitudes < 0.0):
        raise ValueError("Conductance and sensory transport values must be non-negative")

    quantized = np.round(times / float(resolution_ms)) * float(resolution_ms)
    changed = np.r_[True, amplitudes[1:] != amplitudes[:-1]]
    selected_times = quantized[changed]
    selected_values = amplitudes[changed]
    keep = np.r_[True, np.diff(selected_times) > 0.0]
    selected_times = selected_times[keep]
    selected_values = selected_values[keep]
    if selected_values[0] == 0.0:
        selected_times = selected_times[1:]
        selected_values = selected_values[1:]
    return selected_times.astype(float).tolist(), selected_values.astype(float).tolist()


def _create_step_transport(
    nest_instance,
    *,
    times_ms,
    values,
    receptor_type: int,
    target_gids,
    resolution_ms: float,
):
    if int(receptor_type) == 0:
        raise ValueError("Mechanistic conductance transport must never use I_STIM port 0")
    amplitude_times, amplitude_values = _compressed_step_payload(
        times_ms,
        values,
        resolution_ms=resolution_ms,
    )
    if not amplitude_times or not np.any(np.asarray(amplitude_values) > 0.0):
        return None
    generator = nest_instance.Create("step_current_generator")
    stop_ms = max(float(amplitude_times[-1]) + float(resolution_ms), float(np.max(times_ms)))
    generator.set(
        {
            "amplitude_times": amplitude_times,
            "amplitude_values": amplitude_values,
            "start": 0.0,
            "stop": stop_ms,
        }
    )
    nest_instance.Connect(
        generator,
        nest_instance.NodeCollection(list(target_gids)),
        syn_spec={"receptor_type": int(receptor_type)},
    )
    return generator


def _create_sensory_poisson_drive(
    nest_instance,
    *,
    times_ms,
    rate_hz,
    mossy_fiber_gids,
    resolution_ms: float,
):
    rate_times, rate_values = _compressed_step_payload(
        times_ms,
        rate_hz,
        resolution_ms=resolution_ms,
    )
    if not rate_times or not np.any(np.asarray(rate_values) > 0.0):
        return None
    if not mossy_fiber_gids:
        raise RuntimeError("Sensory TUS route requires mapped mossy_fibers GIDs")
    source = nest_instance.Create("inhomogeneous_poisson_generator")
    source.set(
        {
            "rate_times": rate_times,
            "rate_values": rate_values,
            "start": 0.0,
            "stop": max(float(rate_times[-1]) + float(resolution_ms), float(np.max(times_ms))),
        }
    )
    nest_instance.Connect(source, nest_instance.NodeCollection(list(mossy_fiber_gids)))
    return source


def apply_mechanistic_reversals(nest_instance, type_to_gids, plan):
    """Apply the producing asset's reversal and read every target neuron back."""
    report = {}
    for cell_type, values in plan.metadata["effective_reversals_by_cell_type"].items():
        if not all(np.isfinite(float(value)) for value in values.values()):
            raise ValueError("Non-finite mechanism reversal")
        gids = [int(gid) for gid in type_to_gids[cell_type]]
        nodes = nest_instance.NodeCollection(gids)
        nodes.set(dict(values))
        observed = {}
        for key, expected in values.items():
            readback = np.atleast_1d(nodes.get(key)).astype(float)
            if readback.size != len(nodes) or not np.allclose(readback, expected, rtol=0, atol=1e-9):
                raise RuntimeError(f"NEST reversal readback mismatch: {cell_type}.{key}")
            observed[key] = readback.tolist()
        report[cell_type] = {"gids": gids, "requested": dict(values), "readback": observed}
    return report


def inject_mechanistic_tus(
    nest_instance,
    type_to_gids: Mapping[str, object],
    *,
    mode: str,
    config: Mapping[str, object],
    runtime_plan: MechanisticRuntimePlan | None = None,
    placement_positions_by_type: Mapping[str, np.ndarray] | None = None,
    acoustic_field=None,
):
    """Attach spatially sampled conductance transports and the independent MF sensory route."""
    resolution_ms = float(nest_instance.GetKernelStatus("resolution"))
    plan = runtime_plan or build_mechanistic_runtime_plan(
        _mechanistic_protocol_path(config),
        mode=mode,
        dt_ms=float(config.get("mechanistic_dt_ms", 1.0)),
        evidence_mode=str(config.get("mechanistic_evidence_mode", "hypothesis-only")),
    )
    if plan.mode != mode:
        raise RuntimeError(f"Mechanistic runtime plan mode={plan.mode!r} does not match {mode!r}")
    if bool(plan.metadata.get("i_stim_port_used", True)):
        raise RuntimeError("Mechanistic runtime plan attempted to enable legacy I_stim")

    spatial_enabled = placement_positions_by_type is not None or acoustic_field is not None
    if spatial_enabled and (placement_positions_by_type is None or acoustic_field is None):
        raise RuntimeError(
            "Mechanistic spatial runtime requires both placement positions and acoustic field"
        )

    pressure_samples_by_type: dict[str, np.ndarray] = {}
    placement_alignment = {}
    targeting_summary: dict[str, object] = {
        "spatial_sampling_used": False,
        "targeting_gate_pass": None,
    }
    exposure = None
    if spatial_enabled:
        if str(config.get("dn_tus_evidence_mode", "hypothesis_only")) == "formal" and (
            acoustic_field.metadata.get("simulation_kind") == "deterministic_fixture"
            or acoustic_field.metadata.get("formal_use_allowed") is not True
        ):
            raise RuntimeError("blocked_acoustic_targeting: field is not eligible for formal exposure")
        protocol = load_mechanistic_protocol(_mechanistic_protocol_path(config), verify_assets=True,
                                            evidence_mode=str(config.get("mechanistic_evidence_mode", "hypothesis-only")))
        exposure = resolve_exposure(protocol, acoustic_field)
        placement_alignment = validate_tus_position_gid_alignment(
            dict(placement_positions_by_type),
            dict(type_to_gids),
        )
        sampled_types = [
            *MECHANISTIC_DN_CELL_TYPES,
            "purkinje_cell",
        ]
        for cell_type in sampled_types:
            gids = list(type_to_gids.get(cell_type, []))
            if not gids:
                if cell_type == "purkinje_cell":
                    continue
                raise RuntimeError(f"No mapped GIDs for acoustic sampling: {cell_type}")
            samples = sample_acoustic_field(
                acoustic_field,
                np.asarray(placement_positions_by_type[cell_type], dtype=float),
                position_unit="um",
            )
            pressure_samples_by_type[cell_type] = np.asarray(
                samples.pressure_peak_kpa, dtype=float
            )

        dn_pressures = np.concatenate(
            [pressure_samples_by_type[cell_type] for cell_type in MECHANISTIC_DN_CELL_TYPES]
        )
        pc_pressures = pressure_samples_by_type.get("purkinje_cell", np.asarray([], dtype=float))
        dn_p50 = float(np.percentile(dn_pressures, 50.0))
        pc_p95 = float(np.percentile(pc_pressures, 95.0)) if pc_pressures.size else math.inf
        selectivity_ratio = pc_p95 / dn_p50 if dn_p50 > 0.0 else math.inf
        selectivity_limit = float(config.get("dn_pc_selectivity_ratio_max", 0.25))
        targeting_pass = bool(np.isfinite(selectivity_ratio) and selectivity_ratio <= selectivity_limit)
        targeting_summary = {
            "spatial_sampling_used": True,
            "acoustic_field_sha256": acoustic_field.source_sha256,
            "acoustic_evidence_level": acoustic_field.evidence_level,
            "dn_pressure_p50_kpa": dn_p50,
            "pc_pressure_p95_kpa": pc_p95,
            "pc_p95_over_dn_p50": float(selectivity_ratio),
            "selectivity_ratio_max": selectivity_limit,
            "targeting_gate_pass": targeting_pass,
            "targeting_status": "passed" if targeting_pass else "blocked_acoustic_targeting",
        }
        if str(config.get("dn_tus_evidence_mode", "hypothesis_only")) == "formal" and not targeting_pass:
            raise RuntimeError(
                "blocked_acoustic_targeting: PC P95 / DN P50 "
                f"is {selectivity_ratio:.6g}, exceeding {selectivity_limit:.6g}"
            )

    effective_parameters = apply_mechanistic_reversals(nest_instance, type_to_gids, plan)
    stimulated: dict[str, list[int]] = {}
    transports: dict[str, dict[str, object]] = {}
    for cell_type in MECHANISTIC_DN_CELL_TYPES:
        gids = [int(gid) for gid in type_to_gids.get(cell_type, [])]
        if not gids:
            raise RuntimeError(f"No mapped GIDs for mechanistic DN population {cell_type}")
        if spatial_enabled:
            bin_width_kpa = float(config.get("mechanistic_pressure_bin_width_kpa", 5.0))
            if not np.isfinite(bin_width_kpa) or bin_width_kpa <= 0.0:
                raise RuntimeError("mechanistic_pressure_bin_width_kpa must be positive")
            pressures = pressure_samples_by_type[cell_type]
            bin_ids = np.rint(pressures / bin_width_kpa).astype(int)
            cell_groups = []
            for bin_id in sorted(set(bin_ids.tolist())):
                indices = np.flatnonzero(bin_ids == bin_id)
                representative_pressure = float(np.mean(pressures[indices]))
                bin_plan = build_mechanistic_runtime_plan(
                    _mechanistic_protocol_path(config),
                    mode=mode,
                    dt_ms=float(config.get("mechanistic_dt_ms", 1.0)),
                    evidence_mode=str(config.get("mechanistic_evidence_mode", "hypothesis-only")),
                    pressure_kpa_by_cell_type={
                        candidate: representative_pressure
                        for candidate in MECHANISTIC_DN_CELL_TYPES
                    },
                    exposure_record=exposure,
                )
                cell_groups.append(
                    (
                        representative_pressure,
                        [gids[int(index)] for index in indices],
                        bin_plan.waveforms[cell_type],
                    )
                )
        else:
            cell_groups = [(None, gids, plan.waveforms[cell_type])]

        cell_transports = {}
        for group_index, (representative_pressure, group_gids, waveform) in enumerate(cell_groups):
            channel_values = {
                "g_fast_ns": waveform.g_fast_ns,
                "g_k_us_ns": waveform.g_k_us_ns,
                "g_gaba_tonic_ns": waveform.g_gaba_tonic_ns,
            }
            for channel_name, values in channel_values.items():
                port = int(CONDUCTANCE_PORTS[channel_name])
                generator = _create_step_transport(
                    nest_instance,
                    times_ms=waveform.times_ms,
                    values=values,
                    receptor_type=port,
                    target_gids=group_gids,
                    resolution_ms=resolution_ms,
                )
                if generator is not None:
                    cell_transports[f"{channel_name}:bin_{group_index}"] = {
                        "generator": generator,
                        "pressure_kpa": representative_pressure,
                        "n_cells": len(group_gids),
                    }
        if cell_transports:
            stimulated[cell_type] = gids
            transports[cell_type] = cell_transports

    sensory_sources = {
        route_id: source
        for route_id, rate_hz in plan.sensory_rate_hz_by_route.items()
        if (
            source := _create_sensory_poisson_drive(
                nest_instance,
                times_ms=next(iter(plan.waveforms.values())).times_ms,
                rate_hz=rate_hz,
                mossy_fiber_gids=[int(gid) for gid in type_to_gids.get("mossy_fibers", [])],
                resolution_ms=resolution_ms,
            )
        ) is not None
    }
    if len(sensory_sources) == 1:
        sensory_source = next(iter(sensory_sources.values()))
    elif sensory_sources:
        sensory_source = sensory_sources
    else:
        sensory_source = None
    metadata = dict(plan.metadata)
    metadata.update(
        {
            "protocol_id": plan.protocol_id,
            "effective_neuron_parameters": effective_parameters,
            "exposure_record": exposure or plan.metadata["exposure_record"],
            "mode": plan.mode,
            "conductance_transport_ports": dict(CONDUCTANCE_PORTS),
            "i_stim_port_used": False,
            "sensory_source_model": (
                "inhomogeneous_poisson_generator" if sensory_source is not None else "disabled"
            ),
            "sensory_target": "mossy_fibers" if sensory_source is not None else "disabled",
            "sensory_sources_by_route": {
                route_id: "inhomogeneous_poisson_generator"
                for route_id in sensory_sources
            },
            "stimulated_counts_by_type": {
                cell_type: len(gids) for cell_type, gids in stimulated.items()
            },
            "pressure_summary_by_type": {
                cell_type: {
                    "count": int(values.size),
                    "min_kpa": float(np.min(values)),
                    "p50_kpa": float(np.percentile(values, 50.0)),
                    "p95_kpa": float(np.percentile(values, 95.0)),
                    "max_kpa": float(np.max(values)),
                }
                for cell_type, values in pressure_samples_by_type.items()
            },
            "placement_gid_alignment_by_type": placement_alignment,
            "targeting_summary": targeting_summary,
        }
    )
    return plan, stimulated, transports, sensory_source, metadata


def inject_tus_currents(
    scaffold,
    adapter,
    nest_instance,
    type_to_gids,
    effective_targets,
    placement_positions_by_type,
    *,
    tus_model: str,
    tus_model_mode: str,
):
    """
    在已经创建好的 NEST 网络上注入 single-cell-calibrated SONIC/NICE surrogate current。

    返回 (focus_center, count_connected, stimulated_gids_by_type, pressure_summary_by_type)。

    说明：
    - 先根据空间声场得到局部 pressure bins；
    - 再由 `build_sonic_surrogate_profiles` 将 pressure bins 映射为 `I_stim` 电流；
    - 仅对 effective_targets 注入 surrogate current，避免非目标细胞接收伪当量电流。
    - 该路径不求解网络级 sonophore 或 mechanosensitive channel dynamics。
    """
    # 3. 计算空间分布与连接
    model_spec = build_tus_model_spec(tus_model, tus_model_mode)
    surrogate_profiles = build_sonic_surrogate_profiles(model_spec.mode, TUS_CONFIG)
    effective_targets = set(effective_targets or [])
    if not effective_targets:
        raise ValueError("effective_targets is empty; refusing to run TUS injection.")
    print("3. [TUS] Calculating Spatial Distribution & Injecting Stimulus...")
    print(
        f"   [TUS] model={model_spec.tus_model}, mode={model_spec.mode}, "
        f"effective_targets={sorted(effective_targets)}"
    )
    pc_lookup_rows = None
    pc_lookup_path = ""
    pc_lookup_sha256 = ""
    if model_spec.mode == "pc_bidirectional_lookup":
        pc_lookup_rows, pc_lookup_path, pc_lookup_sha256 = load_pc_sonic_lookup_table(
            TUS_CONFIG.get("pc_sonic_lookup_path", DEFAULT_PC_SONIC_LOOKUP_CSV)
        )
        print(
            "   [TUS][PC Lookup] Loaded offline PySONIC/NICE PC table: "
            f"{pc_lookup_path} sha256={pc_lookup_sha256[:12]}..."
        )
    acoustic_field = None
    acoustic_field_config = TUS_CONFIG.get("acoustic_field") or {}
    if acoustic_field_config:
        if not isinstance(acoustic_field_config, dict):
            raise ValueError("acoustic_field must be a mapping")
        if acoustic_field_config.get("mode") != "external_hdf5":
            raise ValueError("Formal DN-TUS runtime requires acoustic_field.mode=external_hdf5")
        acoustic_field = load_acoustic_field(
            Path(str(acoustic_field_config.get("path", ""))),
            expected_sha256=str(acoustic_field_config.get("sha256", "")),
        )
        if acoustic_field.evidence_level in {"analytic_proxy", "synthetic_test"}:
            raise ValueError(
                f"Formal DN-TUS runtime rejects acoustic evidence_level={acoustic_field.evidence_level}"
            )
    dn_adapters = None
    if model_spec.mode == "dn_cell_type_lookup":
        if acoustic_field is None:
            raise ValueError("dn_cell_type_lookup requires an external acoustic field")
        dn_adapters = _load_dn_tus_adapters(TUS_CONFIG, effective_targets)
    
    # --- 准备工作：查找目标输入 receptor_type ---
    # 假设所有相关细胞都使用 eglif_cond_alpha_multisyn_ca 模型
    stim_receptor = None
    try:
        model_defaults = nest_instance.GetDefaults("eglif_cond_alpha_multisyn_ca")
        receptor_types = model_defaults.get("receptor_types", {})
        if model_spec.receptor_name in receptor_types:
            stim_receptor = receptor_types[model_spec.receptor_name]
            print(f"   [TUS] Found receptor '{model_spec.receptor_name}' with ID={stim_receptor}")
        else:
            print(
                f"   [TUS] receptor '{model_spec.receptor_name}' not listed in spike receptor_types; "
                f"available={list(receptor_types.keys())}. "
                "Using default step_current_generator connection for continuous input."
            )
    except Exception as e:
        print(f"   [TUS] Failed to lookup receptor types: {e}")

    # Warn about temporal discretization limits for pulsed stimulation.
    try:
        resolution_ms = float(nest_instance.GetKernelStatus("resolution"))
    except Exception:
        try:
            resolution_ms = float(nest_instance.GetKernelStatus().get("resolution", 0.1))
        except Exception:
            resolution_ms = 0.1

    prf_check = float(TUS_CONFIG.get("prf_hz", 0) or 0)
    if prf_check > 0:
        period_ms = 1000.0 / prf_check
        if period_ms < 2.0 * resolution_ms:
            print(
                f"   ⚠️ [TUS] PRF={prf_check} Hz -> period={period_ms:.4f} ms is close to/under "
                f"2*resolution={2.0*resolution_ms:.4f} ms. Pulses may be poorly represented (aliasing)."
            )

    def _to_step(t_ms: float) -> int:
        # Convert ms -> integer time steps at current resolution, with rounding.
        # Use integer stepping to guarantee representable times for step_current_generator.
        return int(round(float(t_ms) / float(resolution_ms)))

    def _from_step(step: int) -> float:
        return float(step) * float(resolution_ms)

    # Real HDF5 placement is required for focus and pressure computation.
    placement_alignment = validate_tus_position_gid_alignment(
        placement_positions_by_type,
        type_to_gids,
    )

    all_positions = []
    type_positions = {}
    for type_name, gids in type_to_gids.items():
        if type_name == "mossy_fibers" or len(gids) == 0:
            continue
        raw_positions = np.asarray(placement_positions_by_type[type_name], dtype=float)
        type_positions[type_name] = raw_positions
        all_positions.extend(raw_positions)
    all_positions = np.array(all_positions)
    if all_positions.size == 0:
        raise RuntimeError("No cell positions available for TUS focus resolution.")


    # --- 步骤 B: 确定焦点中心 ---
    focus_center = None
    if TUS_CONFIG.get("manual_focus_center") is not None:
        focus_center = np.array(TUS_CONFIG["manual_focus_center"])
        print(f"   🎯 [TUS] Manual Focus Center: {focus_center}")

    if focus_center is None:
        focus_center = np.mean(all_positions, axis=0)

        if TUS_CONFIG["focus_mode"] == "Target":
            target_pos_subset = []
            for t_name, t_pos in type_positions.items():
                if t_name in effective_targets:
                    target_pos_subset.extend(t_pos)

            if len(target_pos_subset) == 0:
                raise RuntimeError(
                    f"No positions available for effective_targets={sorted(effective_targets)}"
                )

            target_pos_subset = np.array(target_pos_subset)
            naive_center = np.mean(target_pos_subset, axis=0)
            if effective_targets == {"purkinje_cell"}:
                dists = np.linalg.norm(target_pos_subset - naive_center, axis=1)
                outer_count = max(1, int(len(dists) * 0.1))
                outer_indices = np.argsort(dists)[-outer_count:]
                outer_cortex = target_pos_subset[outer_indices]
                focus_center = np.mean(outer_cortex, axis=0)
                print(
                    f"      [TUS][Smart Targeting] Focused on Cortex Edge: {focus_center.astype(int)}"
                )
            else:
                focus_center = naive_center

        print(f"   🎯 [TUS] Auto Focus Center: {focus_center}")

    count_connected = 0
    stimulated_gids_by_type = {}  # type_name -> list[gids] with non-zero mech-response eligibility
    pressure_summary_by_type = {}  # type_name -> pressure/stimulation summary

    # --- 步骤 D: 逐个类型计算电流并连接 ---
    all_cell_types = list(type_to_gids.keys())
    pc_bidirectional_table = (
        TUS_CONFIG.get("pc_bidirectional_response_table")
        or build_default_pc_bidirectional_table()
    )
    for type_name in all_cell_types:
        if type_name == "mossy_fibers":
            continue

        try:
            nest_gids = type_to_gids.get(type_name, [])
            if len(nest_gids) == 0:
                continue
            
            if type_name not in type_positions:
                raise RuntimeError(f"Missing real HDF5 placement for {type_name}")
            active_positions = np.asarray(type_positions[type_name], dtype=float)
            if active_positions.shape[0] != len(nest_gids):
                raise RuntimeError(
                    f"GID/placement count mismatch for {type_name}: "
                    f"gids={len(nest_gids)}, positions={active_positions.shape[0]}"
                )
            active_gids = np.array(nest_gids, dtype=int)

            print(f"   [TUS] Processing {type_name}: {len(active_gids)} cells")

            # --- 计算空间压力分布 (kPa) ---
            pressure_samples = None
            if acoustic_field is not None:
                pressure_samples = sample_acoustic_field(
                    acoustic_field,
                    active_positions,
                    position_unit=str(
                        acoustic_field.metadata.get("scaffold_coordinate_unit", "um")
                    ),
                )
                pressures = np.asarray(pressure_samples.pressure_peak_kpa, dtype=float)
            else:
                pressures = calculate_ellipsoidal_pressure(
                    active_positions,
                    focus_center,
                    TUS_CONFIG["tus_max_pressure_kpa"],
                    TUS_CONFIG["beam_fwhm_lateral_um"],
                    TUS_CONFIG["beam_fwhm_axial_um"],
                )

            # 过滤掉低于阈值的压力 (kPa)
            # 这里的 cutoff 只用于裁剪无效连接，不是生物阈值本身。
            p_cutoff = TUS_CONFIG.get("nice_p_thresh_kpa", 50.0)
            if model_spec.mode == "pc_bidirectional" and type_name == "purkinje_cell":
                pc_supported_min_pressure = min(
                    float(pc_bidirectional_table["facilitatory_window"]["min_pressure_kpa"]),
                    float(pc_bidirectional_table["entrainment_window"]["min_pressure_kpa"]),
                    float(pc_bidirectional_table["suppressive_candidate_window"]["min_pressure_kpa"]),
                )
                p_cutoff = max(float(p_cutoff), pc_supported_min_pressure)
            elif model_spec.mode == "pc_bidirectional_lookup" and type_name == "purkinje_cell":
                pc_supported_min_pressure = min(float(row.pressure_kpa) for row in pc_lookup_rows or [])
                p_cutoff = max(float(p_cutoff), pc_supported_min_pressure)
            if model_spec.mode == "dn_cell_type_lookup" and type_name in effective_targets:
                adapter_payload = dn_adapters[type_name]
                adapter_pressures = np.asarray(adapter_payload["pressure_points_kpa"], dtype=float)
                if adapter_pressures.size < 2:
                    raise ValueError(
                        f"Formal DN adapter requires at least two pressure points: {type_name}"
                    )
                outside = (pressures < adapter_pressures[0]) | (pressures > adapter_pressures[-1])
                if np.any(outside):
                    raise ValueError(
                        f"{int(np.sum(outside))} {type_name} cells have pressure outside the "
                        f"formal adapter hull [{adapter_pressures[0]}, {adapter_pressures[-1]}] kPa"
                    )
                valid_mask = np.ones(pressures.shape, dtype=bool)
                p_cutoff = float(adapter_pressures[0])
            else:
                valid_mask = pressures > p_cutoff
            
            valid_gids = active_gids[valid_mask]
            valid_pressures = pressures[valid_mask]
            pressure_quantiles = {}
            if len(pressures):
                for q in (0, 1, 5, 25, 50, 75, 95, 99, 100):
                    pressure_quantiles[f"p{q:02d}_kpa"] = float(np.percentile(pressures, q))
            pressure_summary_by_type[type_name] = {
                "n_total_cells": int(len(active_gids)),
                "n_above_cutoff": int(len(valid_gids)),
                "p_max_kpa": float(np.max(pressures)) if len(pressures) else 0.0,
                "p_p99_kpa": float(np.percentile(pressures, 99)) if len(pressures) else 0.0,
                "pressure_quantiles_kpa": pressure_quantiles,
                "p_cutoff_kpa": float(p_cutoff),
                "p_min_above_cutoff_kpa": float(np.min(valid_pressures)) if len(valid_pressures) else 0.0,
                "p_max_above_cutoff_kpa": float(np.max(valid_pressures)) if len(valid_pressures) else 0.0,
                "p_mean_above_cutoff_kpa": float(np.mean(valid_pressures)) if len(valid_pressures) else 0.0,
                "position_source": TUS_POSITION_SOURCE_REAL_HDF5,
                "acoustic_field_provider": (
                    pressure_samples.provider if pressure_samples is not None else "analytic_ellipsoid"
                ),
                "acoustic_field_sha256": (
                    pressure_samples.field_sha256 if pressure_samples is not None else None
                ),
                "phase_available": bool(
                    pressure_samples is not None and pressure_samples.phase_rad is not None
                ),
                "position_summary_um": _position_summary(active_positions),
                "gid_position_alignment": TUS_GID_POSITION_ALIGNMENT,
                "gid_min": int(np.min(active_gids)) if len(active_gids) else None,
                "gid_max": int(np.max(active_gids)) if len(active_gids) else None,
                "n_direct_stimulated": 0,
                "stimulated_gid_min": None,
                "stimulated_gid_max": None,
                "stimulated_gid_sample": [],
                "responsive_under_model": bool(type_name in effective_targets),
                "direct_current_gain_pA_per_kpa": float(
                    surrogate_profiles.get(type_name, {}).get("gain_pA_per_kpa", 0.0)
                ),
                "direct_current_bias_pA": float(
                    surrogate_profiles.get(type_name, {}).get("bias_pA", 0.0)
                ),
                "pc_bidirectional_response_enabled": bool(
                    model_spec.mode in {"pc_bidirectional", "pc_bidirectional_lookup"}
                ),
                "pc_biophysical_lookup_enabled": bool(model_spec.mode == "pc_bidirectional_lookup"),
                "pc_sonic_lookup_path": pc_lookup_path,
                "pc_sonic_lookup_sha256": pc_lookup_sha256,
                "pc_bidirectional_response_windows": {},
                "pressure_bins": [],
            }

            if len(valid_gids) == 0:
                continue

            if type_name not in effective_targets:
                continue

            # 记录“在当前 TUS 模型下具有非零响应资格”的细胞集合。
            if type_name in effective_targets:
                stimulated_gids = sorted(set(int(gid) for gid in valid_gids.tolist()))
                stimulated_gids_by_type[type_name] = stimulated_gids
                pressure_summary_by_type[type_name]["n_direct_stimulated"] = int(len(stimulated_gids))
                pressure_summary_by_type[type_name]["stimulated_gid_min"] = (
                    int(min(stimulated_gids)) if stimulated_gids else None
                )
                pressure_summary_by_type[type_name]["stimulated_gid_max"] = (
                    int(max(stimulated_gids)) if stimulated_gids else None
                )
                pressure_summary_by_type[type_name]["stimulated_gid_sample"] = stimulated_gids[:10]

            # 分组注入 (Grouping by Pressure)
            pressure_step = float(TUS_CONFIG.get("pressure_bin_step_kpa", 10.0))
            max_P = np.max(valid_pressures)
            
            # 时序配置
            prf = TUS_CONFIG.get("prf_hz", 0)
            dc = TUS_CONFIG["duty_cycle"]
            stim_start = TUS_CONFIG["stim_start"]
            stim_stop = TUS_CONFIG["stim_stop"]
            
            # 连接参数
            conn_spec = "all_to_all"
            syn_spec = {"receptor_type": stim_receptor} if stim_receptor is not None else None

            for P_start in np.arange(0, max_P + pressure_step, pressure_step):
                P_end = P_start + pressure_step
                indices = np.where((valid_pressures >= P_start) & (valid_pressures < P_end))[0]
                if len(indices) == 0:
                    continue

                amplitude_mode = str(
                    TUS_CONFIG.get("pressure_bin_amplitude_mode", "bin_midpoint")
                ).strip().lower()
                if amplitude_mode == "actual_mean":
                    avg_pressure = float(np.mean(valid_pressures[indices]))
                elif amplitude_mode == "bin_midpoint":
                    avg_pressure = (P_start + P_end) / 2.0
                else:
                    raise ValueError(
                        "pressure_bin_amplitude_mode must be 'bin_midpoint' "
                        f"or 'actual_mean', got {amplitude_mode!r}"
                    )
                
                profile = surrogate_profiles.get(type_name, {})
                response_metadata = None
                lookup_waveform_metadata = None
                dn_waveform_metadata = None
                if model_spec.mode == "dn_cell_type_lookup" and type_name in effective_targets:
                    dn_waveform_metadata = _dn_adapter_waveform(
                        dn_adapters[type_name],
                        avg_pressure,
                        float(resolution_ms),
                    )
                    pressure_amplitude = float(dn_waveform_metadata["during_current_pA"])
                elif model_spec.mode == "pc_bidirectional" and type_name == "purkinje_cell":
                    response = evaluate_pc_bidirectional_response(
                        pressure_kpa=avg_pressure,
                        prf_hz=float(prf),
                        duty_cycle=float(dc),
                        sonication_duration_ms=float(stim_stop) - float(stim_start),
                        response_table=pc_bidirectional_table,
                    )
                    response_metadata = response_to_metadata(response)
                    pressure_amplitude = float(response.current_amplitude_pA)
                    window = str(response.response_window)
                    windows = pressure_summary_by_type[type_name][
                        "pc_bidirectional_response_windows"
                    ]
                    windows[window] = int(windows.get(window, 0)) + int(len(indices))
                elif model_spec.mode == "pc_bidirectional_lookup" and type_name == "purkinje_cell":
                    response = lookup_pc_sonic_response(
                        pressure_kpa=avg_pressure,
                        carrier_freq_hz=float(TUS_CONFIG.get("carrier_freq_hz", 500000.0)),
                        prf_hz=float(prf),
                        duty_cycle=float(dc),
                        sonication_duration_ms=float(stim_stop) - float(stim_start),
                        sonophore_radius_nm=float(TUS_CONFIG.get("sonic_sonophore_radius_nm", 32.0)),
                        lookup_rows=pc_lookup_rows,
                        lookup_path=TUS_CONFIG.get("pc_sonic_lookup_path", DEFAULT_PC_SONIC_LOOKUP_CSV),
                        forbid_extrapolation=bool(
                            TUS_CONFIG.get("pc_sonic_lookup_forbid_extrapolation", True)
                        ),
                        allow_suppressive_candidate_injection=bool(
                            TUS_CONFIG.get("pc_sonic_allow_suppressive_candidate_injection", False)
                        ),
                        validated_suppression_current_scale=float(
                            TUS_CONFIG.get("pc_sonic_validated_suppression_current_scale", 1.0)
                        ),
                        validated_suppression_adapter_mode=str(
                            TUS_CONFIG.get(
                                "pc_sonic_validated_suppression_adapter_mode",
                                "adaptive_hyperpolarizing",
                            )
                        ),
                        validated_suppression_recovery_current_pA=float(
                            TUS_CONFIG.get(
                                "pc_sonic_validated_suppression_recovery_current_pA",
                                0.0,
                            )
                        ),
                        validated_suppression_negative_phase_fraction=float(
                            TUS_CONFIG.get(
                                "pc_sonic_validated_suppression_negative_phase_fraction",
                                1.0,
                            )
                        ),
                    )
                    response_metadata = pc_lookup_response_to_metadata(response)
                    pressure_amplitude = float(response.current_amplitude_pA)
                    lookup_waveform = build_pc_nest_transfer_waveform(
                        response,
                        stim_start_ms=float(stim_start),
                        stim_stop_ms=float(stim_stop),
                        resolution_ms=float(resolution_ms),
                    )
                    lookup_waveform_metadata = pc_lookup_waveform_to_metadata(lookup_waveform)
                    window = str(response.response_window)
                    windows = pressure_summary_by_type[type_name][
                        "pc_bidirectional_response_windows"
                    ]
                    windows[window] = int(windows.get(window, 0)) + int(len(indices))
                else:
                    pressure_amplitude = float(
                        profile.get("bias_pA", 0.0)
                        + profile.get("gain_pA_per_kpa", 0.0) * avg_pressure
                    )
                if abs(pressure_amplitude) < 1.0e-12:
                    continue
                pressure_bin_payload = {
                    "p_start_kpa": float(P_start),
                    "p_end_kpa": float(P_end),
                    "evaluated_pressure_kpa": float(avg_pressure),
                    "n_cells": int(len(indices)),
                    "current_amplitude_pA": float(pressure_amplitude),
                }
                if response_metadata is not None:
                    if model_spec.mode == "pc_bidirectional_lookup":
                        pressure_bin_payload["pc_biophysical_lookup_response"] = response_metadata
                        pressure_bin_payload["pc_biophysical_lookup_waveform"] = (
                            lookup_waveform_metadata or {}
                        )
                    else:
                        pressure_bin_payload["pc_bidirectional_response"] = response_metadata
                    pressure_bin_payload["response_window"] = response_metadata["response_window"]
                    pressure_bin_payload["polarity"] = response_metadata["polarity"]
                    pressure_bin_payload["phase_locking_expected"] = bool(
                        response_metadata["phase_locking_expected"]
                    )
                    pressure_bin_payload["post_stim_adaptation_expected"] = bool(
                        response_metadata["post_stim_adaptation_expected"]
                    )
                if dn_waveform_metadata is not None:
                    pressure_bin_payload["dn_cell_type_adapter_waveform"] = dict(
                        dn_waveform_metadata
                    )
                    pressure_bin_payload["adapter_status"] = dn_adapters[type_name]["status"]
                    pressure_bin_payload["adapter_evidence_level"] = dn_adapters[type_name][
                        "evidence_level"
                    ]
                pressure_summary_by_type[type_name]["pressure_bins"].append(pressure_bin_payload)

                amplitude_times = []
                amplitude_values = []

                # 生成波形 (Pulse or Continuous)
                
                if dn_waveform_metadata is not None:
                    amplitude_times = list(dn_waveform_metadata["amplitude_times_ms"])
                    amplitude_values = list(dn_waveform_metadata["amplitude_values_pA"])
                elif lookup_waveform_metadata is not None:
                    amplitude_times = list(
                        lookup_waveform_metadata.get("amplitude_times_ms", []) or []
                    )
                    amplitude_values = list(
                        lookup_waveform_metadata.get("amplitude_values_pA", []) or []
                    )
                elif prf > 0:
                    # Build pulse schedule on integer time steps to avoid "not representable in current resolution".
                    prf_f = float(prf)
                    period_ms = 1000.0 / prf_f
                    on_dur_ms = float(period_ms) * float(dc)

                    start_step = _to_step(stim_start)
                    stop_step = _to_step(stim_stop)
                    period_steps = max(1, _to_step(period_ms))
                    on_steps = max(1, _to_step(on_dur_ms))

                    t_step = start_step
                    last_step = None
                    while t_step < stop_step:
                        # ON edge
                        if last_step is None or t_step > last_step:
                            amplitude_times.append(_from_step(t_step))
                            amplitude_values.append(pressure_amplitude)
                            last_step = t_step

                        # OFF edge
                        off_step = min(t_step + on_steps, stop_step)
                        if off_step > last_step:
                            amplitude_times.append(_from_step(off_step))
                            amplitude_values.append(0.0)
                            last_step = off_step

                        t_step += period_steps

                    # Ensure we end at exactly stop_step with 0 amplitude
                    if last_step is None or last_step < stop_step:
                        amplitude_times.append(_from_step(stop_step))
                        amplitude_values.append(0.0)
                else:
                    eff_pressure = pressure_amplitude
                    # Continuous mode: inject a constant surrogate-current block over the stimulus window.
                    start_step = _to_step(stim_start)
                    stop_step = _to_step(stim_stop)
                    amplitude_times = [_from_step(start_step), _from_step(stop_step)]
                    amplitude_values = [eff_pressure, 0.0]

                stim_gen = nest_instance.Create("step_current_generator")
                # Also quantize start/stop of generator itself.
                gen_start = _from_step(_to_step(stim_start))
                waveform_stop = (
                    float(dn_waveform_metadata["stop_ms"])
                    if dn_waveform_metadata is not None
                    else float(stim_stop + 100.0)
                )
                gen_stop = _from_step(_to_step(waveform_stop))
                stim_gen.set(
                    {
                        "amplitude_values": amplitude_values,
                        "amplitude_times": amplitude_times,
                        "start": gen_start,
                        "stop": gen_stop,
                    }
                )
                
                # 连接
                if syn_spec:
                    nest_instance.Connect(stim_gen, nest_instance.NodeCollection(list(valid_gids[indices])), syn_spec=syn_spec)
                else:
                    # 如果找不到 receptor，尝试默认连接（可能会落到默认 receptor 或报错）
                    nest_instance.Connect(stim_gen, nest_instance.NodeCollection(list(valid_gids[indices])))
                
                count_connected += len(valid_gids[indices])

            print(
                f"   [TUS] Injected surrogate current into {len(valid_gids)} {type_name} cells "
                f"(responsive={type_name in effective_targets})."
            )

        except Exception as e:
            raise RuntimeError(f"TUS injection failed for {type_name}: {e}") from e

    family_counts = assert_target_consistency(
        model_spec.tus_model,
        model_spec.mode,
        stimulated_gids_by_type,
    )
    print(f"   ✅ [TUS] Connected {count_connected} cells.")
    pressure_summary_by_type["_family_counts"] = family_counts
    pressure_summary_by_type["_tus_model"] = model_spec.tus_model
    pressure_summary_by_type["_tus_mode"] = model_spec.mode
    pressure_summary_by_type["_pc_sonic_lookup_path"] = pc_lookup_path
    pressure_summary_by_type["_pc_sonic_lookup_sha256"] = pc_lookup_sha256
    pressure_summary_by_type["_pc_sonic_lookup_manifest_path"] = str(
        TUS_CONFIG.get("pc_sonic_lookup_manifest_path", DEFAULT_PC_SONIC_LOOKUP_MANIFEST)
    )
    pressure_summary_by_type["_position_source"] = TUS_POSITION_SOURCE_REAL_HDF5
    pressure_summary_by_type["_gid_position_alignment"] = TUS_GID_POSITION_ALIGNMENT
    pressure_summary_by_type["_position_summary_by_type"] = {
        cell_type: _position_summary(positions)
        for cell_type, positions in type_positions.items()
    }
    pressure_summary_by_type["_placement_gid_alignment_by_type"] = placement_alignment
    return focus_center, count_connected, stimulated_gids_by_type, pressure_summary_by_type

def run_tus_simulation():
    # 1) 静默掉一批已知“无用但很吵”的 warning / log
    if not _VERBOSE:
        logging.getLogger().setLevel(logging.ERROR)
        try:
            from bsb._package_spec import PackageRequirementWarning  # type: ignore

            warnings.filterwarnings("ignore", category=PackageRequirementWarning)
        except Exception:
            pass
        warnings.filterwarnings("ignore", message="Models is deprecated*")

    files = sorted(glob.glob(TUS_CONFIG["search_pattern"]))
    if not files:
        raise FileNotFoundError(
            f"No input HDF5 matched search_pattern={TUS_CONFIG['search_pattern']!r}."
        )

    tus_enabled = bool(TUS_CONFIG.get("tus_enabled", False))
    selected_hdf5 = TUS_CONFIG.get("selected_hdf5", None)
    dry_run = bool(TUS_CONFIG.get("dry_run", False))
    tus_model = normalize_tus_model(str(TUS_CONFIG.get("tus_model", "sonic_surrogate")))
    tus_model_mode = normalize_tus_mode(
        tus_model,
        str(TUS_CONFIG.get("tus_surrogate_mode", "pc_dominant")),
    )
    tus_model_spec = build_tus_model_spec(tus_model, tus_model_mode)
    canonical_scaffold_guard_path = None
    canonical_scaffold_guard_sha256 = ""
    if tus_enabled and tus_model == "dn_mechanistic_conductance":
        (
            canonical_scaffold_guard_path,
            canonical_scaffold_guard_sha256,
        ) = canonical_scaffold_hash_guard(TUS_CONFIG)
    sonic_calibration: dict | None = None
    if tus_enabled and tus_model == "sonic_surrogate":
        sonic_calibration = apply_calibration_to_config(TUS_CONFIG)
        print(
            "1. [TUS] PySONIC phase-3 calibration: "
            f"pc_gain={float(TUS_CONFIG.get('sonic_pc_gain_pA_per_kpa', 0.0)):.4f} pA/kPa, "
            f"dn_gain={float(TUS_CONFIG.get('sonic_dn_gain_pA_per_kpa', 0.0)):.4f} pA/kPa, "
            f"duty={float(TUS_CONFIG.get('duty_cycle', 0.0)):.3f}"
        )
    elif tus_enabled and tus_model == "sonic_biophysical_lookup":
        print("1. [TUS] Offline PC SONIC lookup mode: linear gain calibration skipped.")
    elif tus_enabled and tus_model == "dn_mechanistic_conductance":
        print(
            "1. [TUS] DN mechanistic conductance mode: ports 1/2/3 carry "
            "precomputed conductances; port 0 is disabled."
        )
    elif tus_enabled:
        print("1. [TUS] DN response-surface mode: shared linear gain calibration skipped.")
    effective_targets: list[str] = []
    tus_intervention_label, tus_effect_claim_scope, network_calibration_overlay_enabled = (
        resolve_tus_intervention_label(TUS_CONFIG, tus_enabled)
    )
    TUS_CONFIG["tus_intervention_label"] = tus_intervention_label
    TUS_CONFIG["tus_effect_claim_scope"] = tus_effect_claim_scope
    TUS_CONFIG["network_calibration_overlay_enabled"] = bool(
        network_calibration_overlay_enabled
    )

    # 仅在 TUS 模式下强制“只跑选定的一个 hdf5”
    if tus_enabled:
        effective_targets = resolve_effective_targets(
            tus_model,
            tus_model_mode,
            TUS_CONFIG.get("focus_target_types"),
        )
        if selected_hdf5:
            # 支持相对路径/绝对路径；若传的是文件名则在当前目录下找
            if os.path.exists(selected_hdf5):
                files = [selected_hdf5]
            else:
                # 退化：把它当作文件名，在 glob 结果里匹配 basename
                matches = [f for f in files if os.path.basename(f) == os.path.basename(selected_hdf5)]
                if not matches:
                    raise FileNotFoundError(
                        f"selected_hdf5={selected_hdf5!r} does not exist/match. candidates={files}"
                    )
                files = [matches[0]]
        else:
            if len(files) != 1:
                raise RuntimeError(
                    "TUS mode requires an explicit single input HDF5. "
                    f"matched={files}. Please set selected_hdf5/--hdf5."
                )
        if tus_model == "dn_mechanistic_conductance":
            files = [str(validate_mechanistic_runtime_scaffold_path(path)) for path in files]

    if (not tus_enabled) and len(files) > 1:
        out_name = str(TUS_CONFIG.get("output_filename_basal", "auto"))
        if out_name.lower() != "auto":
            raise RuntimeError(
                "Basal mode matched multiple HDF5 inputs while output_filename_basal "
                f"is fixed to {out_name!r}; this risks stale-data overwrite."
            )

    n_runs = _validated_int_config("n_runs", 1, minimum=1)
    seed_base = _validated_int_config("seed_base", 0, minimum=0)

    out_dir = os.path.abspath(
        TUS_CONFIG["output_dir_tus"] if tus_enabled else TUS_CONFIG["output_dir_basal"]
    )
    os.makedirs(out_dir, exist_ok=True)

    def _output_path_for_hdf5(hdf5_file: str) -> str:
        """
        为每个输入 hdf5 生成对应的输出 .h5 路径，避免批处理覆盖。
        - basal-only: 默认使用输入文件名（stem）作为输出名
        - tus: 通常只跑单个文件，默认使用配置中的 output_filename_tus
        """
        if tus_enabled:
            out_name = TUS_CONFIG.get("output_filename_tus", "dn_electrophys_tus.h5")
            # 允许用户写 "auto"，但 TUS 一般只跑一个文件；这里也支持自动命名以保持一致
            if out_name is None or str(out_name).lower() == "auto":
                stem = os.path.splitext(os.path.basename(hdf5_file))[0]
                out_name = f"{stem}.h5"
        else:
            out_name = TUS_CONFIG.get("output_filename_basal", "auto")
            if out_name is None or str(out_name).lower() == "auto":
                stem = os.path.splitext(os.path.basename(hdf5_file))[0]
                out_name = f"{stem}.h5"
        return os.path.abspath(os.path.join(out_dir, str(out_name)))

    # max_rate logic removed for NICE model

    if dry_run:
        if tus_enabled:
            print(
                f"🧪 [DRY-RUN] tus_model={tus_model_spec.tus_model}, "
                f"tus_model_mode={tus_model_spec.mode}, effective_targets={effective_targets}, "
                f"intervention_label={tus_intervention_label}"
            )
        mode = "TUS" if tus_enabled else "BASAL"
        print(f"🧪 [DRY-RUN] 模式={mode}，将处理文件: {files}")
        print(f"🧪 [DRY-RUN] n_runs={n_runs}, seed_base={seed_base}")
        for file_index, fpath in enumerate(files):
            canonical_output_path = _output_path_for_hdf5(fpath)
            for run_index in range(1, n_runs + 1):
                seed_python, seed_nest = _seed_pair(seed_base, file_index, run_index)
                run_output_path = (
                    canonical_output_path if n_runs == 1 else _repeat_output_path(canonical_output_path, run_index)
                )
                os.makedirs(os.path.dirname(run_output_path), exist_ok=True)
                marker = " [representative-canonical]" if run_index == 1 else ""
                print(
                    "🧪 [DRY-RUN] "
                    f"run={run_index}/{n_runs}, seed_python={seed_python}, seed_nest={seed_nest}, "
                    f"output={run_output_path}{marker}"
                )
            if n_runs > 1:
                print(f"🧪 [DRY-RUN] representative canonical copy: {canonical_output_path}")
        return []

    # BSB v6：仅在真正要跑仿真时才导入（避免在 --dry-run 或未安装依赖时直接崩溃）
    _patch_bsb_runtime_compat()
    try:
        from bsb import from_storage, Configuration  # type: ignore
    except ModuleNotFoundError as e:
        print("❌ 缺少依赖：bsb。当前环境无法运行仿真。")
        print("   你仍可用 --dry-run 检查 hdf5 选择逻辑。")
        raise e
    _patch_bsb_mpi4py_single_rank_storage()

    session_id = current_session_id()
    module_name = str(TUS_CONFIG.get("module_name", "run_batch_tus"))
    results = []

    for file_index, hdf5_file in enumerate(files):
        canonical_output_path = _output_path_for_hdf5(hdf5_file)
        os.makedirs(os.path.dirname(canonical_output_path), exist_ok=True)
        for run_index in range(1, n_runs + 1):
            run_output_path = (
                canonical_output_path if n_runs == 1 else _repeat_output_path(canonical_output_path, run_index)
            )
            os.makedirs(os.path.dirname(run_output_path), exist_ok=True)
            representative_canonical = run_index == 1
            seed_python, seed_nest = _seed_pair(seed_base, file_index, run_index)
            simulation_config_seed = int(seed_nest)
            run_id = (
                f"{session_id}:{module_name}:{os.path.splitext(os.path.basename(hdf5_file))[0]}"
                f":run{run_index:03d}"
            )
            print(
                "🚀 Processing: "
                f"{hdf5_file} [run {run_index}/{n_runs}, seed_python={seed_python}, seed_nest={seed_nest}]"
            )
            tmp_output_path = None
            canonical_tmp_path = None
            focus_center = None
            _count_connected = 0
            stimulated_gids_by_type = {}
            pressure_summary_by_type = {}
            family_counts = {}
            tus_metadata_audit = {}
            param_override_stats = {}
            placement_positions_by_type = {}
            mechanistic_runtime_plan = None
            mechanistic_runtime_metadata = {}
            mechanistic_model_switches = {}
            acoustic_indices = estimate_acoustic_indices(
                float(TUS_CONFIG.get("tus_max_pressure_kpa", 0.0) or 0.0),
                float(TUS_CONFIG.get("duty_cycle", 0.0) or 0.0),
                float(TUS_CONFIG.get("carrier_freq_hz", 0.0) or 0.0),
            )

            try:
                _set_python_seeds(seed_python)

                # bsb_nest 在 import 时会 import nest，从而打印 NEST banner；默认静默
                _patch_bsb_runtime_compat()
                with _suppress_fds(enabled=not _VERBOSE):
                    from bsb_nest import NestAdapter  # type: ignore

                # 延迟导入 nest（避免 import 时打印 banner）
                globals()["nest"] = _import_nest_quiet()
                _patch_nest_module_install(nest)
                # 1. 加载
                print("1. Loading Scaffold...")
                nest.ResetKernel()
                scaffold = from_storage(hdf5_file)

                # 2. Prepare NEST Simulator
                nest.SetKernelStatus(
                    {
                        "resolution": 0.1,
                        "print_time": False,
                        "rng_seed": seed_nest,
                    }
                )

                # 3. Setup BSB Nest Adapter and Network
                simulation_name = "nest_basal_activity"
                sim_config = None
                config = scaffold.configuration
                try:
                    sim_config = config.simulations[simulation_name]
                except Exception:
                    sim_config = scaffold.get_simulation(simulation_name) if hasattr(scaffold, "get_simulation") else None

                if hasattr(sim_config, "resolution"):
                    sim_config.resolution = 0.1
                else:
                    try:
                        sim_config["resolution"] = 0.1
                    except Exception:
                        pass
                resolved_modules = _patch_sim_config_modules(sim_config)
                if resolved_modules:
                    print(
                        "   [NEST] Modules: "
                        + ", ".join(os.path.basename(str(module)) for module in resolved_modules)
                    )
                simulation_seed_applied = _apply_simulation_seed(sim_config, simulation_config_seed)
                extended_baseline_sources = configure_simulation_duration(
                    sim_config,
                    float(TUS_CONFIG["sim_duration"]),
                )
                print(
                    "   [Seed] "
                    f"kernel_rng_seed={seed_nest}, sim_config.seed={simulation_config_seed}, "
                    f"applied={simulation_seed_applied}"
                )
                print(
                    "   [Duration] Extended simulation and baseline sources to "
                    f"{float(TUS_CONFIG['sim_duration'])} ms "
                    f"({len(extended_baseline_sources)} source devices)."
                )

                if tus_enabled and tus_model_spec.tus_model == "dn_mechanistic_conductance":
                    mechanistic_model_switches = configure_mechanistic_dn_models(sim_config)
                    print(
                        "   [TUS][Mechanistic] Switched only DN_E, DN_I_local and DN_I_NO "
                        f"to {MECHANISTIC_NEST_MODEL} before adapter.prepare."
                    )

                adapter = NestAdapter(scaffold)
                if hasattr(adapter, "comm"):
                    adapter.comm._comm = DummyCommunicator()

                print("2. Preparing NEST Network (adapter.prepare)...")
                with _suppress_fds(enabled=not _VERBOSE):
                    adapter.prepare(sim_config)
                print("   ✅ NEST Network Created.")

                print("3. Mapping GIDs by signature...")
                v2_types = _v2_cell_types(hdf5_file)
                type_to_gids = map_gids_by_signature(nest, cell_types=v2_types)
                for t, gids in type_to_gids.items():
                    if len(gids) > 0:
                        print(f"   ✅ [TUS] Signature-mapped {t}: {len(gids)} gids")

                if tus_enabled:
                    expected_position_types = [
                        cell_type
                        for cell_type, gids in type_to_gids.items()
                        if cell_type != "mossy_fibers" and len(gids) > 0
                    ]
                    placement_positions_by_type = load_hdf5_placement_positions(
                        hdf5_file,
                        expected_position_types,
                    )
                    validate_tus_position_gid_alignment(
                        placement_positions_by_type,
                        type_to_gids,
                    )
                    print(
                        "   [TUS] Real HDF5 placement loaded: "
                        + ", ".join(
                            f"{cell_type}={len(positions)}"
                            for cell_type, positions in sorted(placement_positions_by_type.items())
                        )
                    )

                io_gids = type_to_gids.get("io", [])
                if len(io_gids) > 0:
                    print(f"   🔧 [HOTFIX] Manually attaching spike_recorder to {len(io_gids)} IO neurons...")
                    io_sr = nest.Create("spike_recorder")
                    nest.Connect(nest.NodeCollection(list(io_gids)), io_sr)

                print("4. Loading optimized parameters...")
                best, params_source_path = _load_parameter_payload()
                params_source_sha256 = _safe_sha256_file(params_source_path)
                sim_params = {} if v2_types is not None else dict(DEFAULT_PARAMS)
                if best and "params" in best:
                    sim_params.update(best["params"])
                    print(
                        f"   ✅ Loaded {len(best['params'])} optimized parameters from "
                        f"{os.path.basename(params_source_path)}"
                    )
                else:
                    print("   ⚠️ No best_params.json found, using defaults from auto_tune.py")

                if _is_sca_like_input(hdf5_file):
                    print("   🏷️  SCA Mode Detected: Applying pathology overrides...")
                    sim_params["I_e__purkinje_cell"] = 353.25

                base_pathology_overrides = TUS_CONFIG.get("base_pathology_overrides")
                if base_pathology_overrides is not None:
                    if not isinstance(base_pathology_overrides, dict):
                        raise TypeError(
                            "TUS_CONFIG['base_pathology_overrides'] must be a dict when provided."
                        )
                    sim_params.update(base_pathology_overrides)
                    print(
                        "   [BasePathology] Applied paired baseline overrides: "
                        + ", ".join(
                            f"{key}={base_pathology_overrides[key]}"
                            for key in sorted(base_pathology_overrides.keys())
                        )
                    )

                sim_param_overrides = TUS_CONFIG.get("sim_param_overrides")
                if sim_param_overrides is not None:
                    if not isinstance(sim_param_overrides, dict):
                        raise TypeError(
                            "TUS_CONFIG['sim_param_overrides'] must be a dict when provided."
                        )
                    sim_params.update(sim_param_overrides)
                    print(
                        "   [Canonical] Applied explicit simulation parameter overrides: "
                        + ", ".join(
                            f"{key}={sim_param_overrides[key]}"
                            for key in sorted(sim_param_overrides.keys())
                        )
                    )

                mechanistic_network_ablation_overrides = TUS_CONFIG.get(
                    "mechanistic_network_ablation_overrides"
                )
                if mechanistic_network_ablation_overrides:
                    if not isinstance(mechanistic_network_ablation_overrides, dict):
                        raise TypeError(
                            "TUS_CONFIG['mechanistic_network_ablation_overrides'] must be a dict."
                        )
                    sim_params.update(mechanistic_network_ablation_overrides)
                    print(
                        "   [TUS][Ablation] Applied network mechanism overrides: "
                        + ", ".join(
                            f"{key}={mechanistic_network_ablation_overrides[key]}"
                            for key in sorted(mechanistic_network_ablation_overrides)
                        )
                    )

                if TUS_CONFIG.get("weight_override") is not None:
                    w_over = float(TUS_CONFIG["weight_override"])
                    print(f"   ✂️  [Dissection] Overriding PC->DN weights to {w_over}")
                    sim_params["w__purkinje_to_dn_excitatory_glutamatergic"] = w_over
                    sim_params["w__purkinje_to_dn_inhibitory_gabaergic"] = w_over

                if tus_enabled and tus_model_spec.tus_model == "dn_mechanistic_conductance":
                    acoustic_field_config = TUS_CONFIG.get("acoustic_field") or {}
                    if acoustic_field_config.get("mode") != "external_hdf5":
                        raise RuntimeError(
                            "Mechanistic DN-TUS requires acoustic_field.mode=external_hdf5"
                        )
                    mechanistic_acoustic_field = load_acoustic_field(
                        Path(str(acoustic_field_config.get("path", ""))),
                        expected_sha256=str(acoustic_field_config.get("sha256", "")),
                    )
                    print(
                        f"5. [TUS] Injecting mechanistic conductance transport "
                        f"(mode={tus_model_spec.mode})..."
                    )
                    (
                        mechanistic_runtime_plan,
                        stimulated_gids_by_type,
                        _mechanistic_transports,
                        _sensory_source,
                        mechanistic_runtime_metadata,
                    ) = inject_mechanistic_tus(
                        nest,
                        type_to_gids,
                        mode=tus_model_spec.mode,
                        config=TUS_CONFIG,
                        placement_positions_by_type=placement_positions_by_type,
                        acoustic_field=mechanistic_acoustic_field,
                    )
                    active_ablations = set(
                        mechanistic_runtime_metadata.get("active_ablations", [])
                    )
                    complete_direct_ablation = bool(
                        active_ablations
                        & {
                            "direct_all_off",
                            "fast_mechano_excitation_off",
                            "potassium_us_off",
                            "potassium_ahp_off",
                            "dn_i_local_response_off",
                            "slow_tonic_gaba_off",
                            "astrocytic_state_off",
                        }
                    ) and not stimulated_gids_by_type
                    if complete_direct_ablation:
                        family_counts = {"pc": 0, "dn": 0}
                    else:
                        family_counts = assert_target_consistency(
                            tus_model_spec.tus_model,
                            tus_model_spec.mode,
                            stimulated_gids_by_type,
                        )
                    pressure_summary_by_type = {
                        "_mechanistic_runtime": mechanistic_runtime_metadata,
                        "_position_source": TUS_POSITION_SOURCE_REAL_HDF5,
                        "_gid_position_alignment": TUS_GID_POSITION_ALIGNMENT,
                        "_position_summary_by_type": {
                            cell_type: _position_summary(positions)
                            for cell_type, positions in placement_positions_by_type.items()
                        },
                        "_placement_gid_alignment_by_type": mechanistic_runtime_metadata.get(
                            "placement_gid_alignment_by_type", {}
                        ),
                    }
                    tus_metadata_audit = {
                        "direct_drive_by_type": {
                            cell_type: cell_type in stimulated_gids_by_type
                            for cell_type in MECHANISTIC_DN_CELL_TYPES
                        },
                        "pressure_range_by_type": mechanistic_runtime_metadata.get(
                            "pressure_summary_by_type", {}
                        ),
                        "current_amplitude_range_by_type": {},
                        "pc_bidirectional_response_by_type": {},
                        "stimulus_timing": {
                            "dt_ms": mechanistic_runtime_plan.dt_ms,
                            "transport": "conductance_control_not_membrane_current",
                        },
                        "targeting_summary": mechanistic_runtime_metadata,
                    }
                    print(
                        "   ✅ [Mechanistic] Conductance ports 1/2/3 attached; "
                        "I_stim port 0 unused; sensory drive routed through mossy_fibers."
                    )
                elif tus_enabled:
                    print(
                        f"5. [TUS] Injecting stimulus "
                        f"(tus_model={tus_model_spec.tus_model}, tus_model_mode={tus_model_spec.mode})..."
                    )
                    focus_center, _count_connected, stimulated_gids_by_type, pressure_summary_by_type = inject_tus_currents(
                        scaffold,
                        adapter,
                        nest,
                        type_to_gids,
                        effective_targets,
                        placement_positions_by_type,
                        tus_model=tus_model_spec.tus_model,
                        tus_model_mode=tus_model_spec.mode,
                    )
                    family_counts = assert_target_consistency(
                        tus_model_spec.tus_model,
                        tus_model_spec.mode,
                        stimulated_gids_by_type,
                    )
                    tus_metadata_audit = build_tus_metadata_audit(
                        pressure_summary_by_type=pressure_summary_by_type,
                        surrogate_profiles=build_sonic_surrogate_profiles(
                            tus_model_spec.mode,
                            TUS_CONFIG,
                        ),
                        effective_targets=effective_targets,
                        config=TUS_CONFIG,
                        stimulated_gids_by_type=stimulated_gids_by_type,
                        resolution_ms=float(nest.GetKernelStatus("resolution")),
                    )
                    print(
                        "   ✅ [Biophys] SONIC surrogate current path active; "
                        "mechanosensitive conductance pathway has been removed."
                    )
                else:
                    print("5. [BASAL] TUS disabled: using basal activity (clean tuning).")

                print("6. Applying parameter overrides...")
                readback_validate = bool(TUS_CONFIG.get("readback_validate_overrides", False))
                readback_targets = TUS_CONFIG.get("readback_validation_targets")
                param_override_stats = _apply_param_overrides(
                    nest,
                    type_to_gids,
                    sim_params,
                    enable_readback_validation=readback_validate,
                    validation_targets=readback_targets,
                )
                print("   ✅ Parameter overrides applied successfully.")
                if readback_validate:
                    readback_summary = (
                        param_override_stats.get("readback_validation", {}).get("summary", {})
                    )
                    n_pass = int(readback_summary.get("pass", 0))
                    n_warn = int(readback_summary.get("warn", 0))
                    n_missing = int(readback_summary.get("missing", 0))
                    print(
                        "   [Readback] "
                        f"pass={n_pass}, warn={n_warn}, missing={n_missing}"
                    )
                    if bool(TUS_CONFIG.get("readback_validation_require_clean", False)):
                        if n_warn > 0 or n_missing > 0:
                            raise RuntimeError(
                                "Override readback validation failed in strict mode: "
                                f"warn={n_warn}, missing={n_missing}"
                            )

                sim_duration = float(TUS_CONFIG["sim_duration"])
                print(f"7. Simulating for {sim_duration}ms...")
                nest.Simulate(sim_duration)

                os.makedirs(os.path.dirname(run_output_path) or ".", exist_ok=True)
                fd_tmp, tmp_output_path = tempfile.mkstemp(
                    prefix="run_batch_tus_",
                    suffix=".h5",
                    dir="/tmp",
                )
                os.close(fd_tmp)
                if os.path.exists(tmp_output_path):
                    os.remove(tmp_output_path)

                print(f"8. Writing labeled results to: {run_output_path}")
                with h5py.File(tmp_output_path, "w") as f:
                    meta = f.create_group("metadata")
                    meta.attrs["run_id"] = run_id
                    meta.attrs["manifest_session_id"] = session_id
                    meta.attrs["module_name"] = module_name
                    meta.attrs["source_scaffold"] = hdf5_file
                    meta.attrs["duration_ms"] = TUS_CONFIG["sim_duration"]
                    meta.attrs["population_gids_json"] = _json_dumps_safe({
                        name: [int(gid) for gid in gids] for name, gids in type_to_gids.items()
                    })
                    meta.attrs["tus_enabled"] = tus_enabled
                    meta.attrs["selected_hdf5"] = str(selected_hdf5 or "")
                    meta.attrs["search_pattern"] = str(TUS_CONFIG["search_pattern"])
                    meta.attrs["seed_base"] = int(seed_base)
                    meta.attrs["seed_python"] = int(seed_python)
                    meta.attrs["seed_nest"] = int(seed_nest)
                    meta.attrs["simulation_config_seed"] = int(simulation_config_seed)
                    meta.attrs["run_index"] = int(run_index)
                    meta.attrs["n_runs_total"] = int(n_runs)
                    meta.attrs["canonical_output_h5"] = canonical_output_path
                    meta.attrs["representative_canonical"] = bool(representative_canonical)
                    meta.attrs["params_source_path"] = str(params_source_path)
                    if params_source_sha256:
                        meta.attrs["params_source_sha256"] = str(params_source_sha256)
                    meta.attrs["readback_validate_overrides"] = bool(
                        TUS_CONFIG.get("readback_validate_overrides", False)
                    )
                    meta.attrs["readback_validation_require_clean"] = bool(
                        TUS_CONFIG.get("readback_validation_require_clean", False)
                    )
                    meta.attrs["tus_intervention_label"] = tus_intervention_label
                    meta.attrs["tus_effect_claim_scope"] = tus_effect_claim_scope
                    meta.attrs["network_calibration_overlay_enabled"] = bool(
                        network_calibration_overlay_enabled
                    )
                    meta.attrs["base_pathology_label"] = str(
                        TUS_CONFIG.get("base_pathology_label") or ""
                    )
                    meta.attrs["base_pathology_overrides_json"] = _json_dumps_safe(
                        TUS_CONFIG.get("base_pathology_overrides") or {}
                    )
                    meta.attrs["sim_param_overrides_json"] = _json_dumps_safe(
                        TUS_CONFIG.get("sim_param_overrides") or {}
                    )
                    meta.attrs["param_override_stats_json"] = _json_dumps_safe(param_override_stats)
                    if isinstance(param_override_stats, dict) and "readback_validation" in param_override_stats:
                        readback_validation = param_override_stats.get("readback_validation", {})
                        meta.attrs["param_override_readback_summary_json"] = _json_dumps_safe(
                            readback_validation.get("summary", {})
                        )
                        meta.attrs["param_override_readback_items_json"] = _json_dumps_safe(
                            readback_validation.get("items", {})
                        )
                    if tus_enabled:
                        meta.attrs["tus_model"] = tus_model_spec.tus_model
                        meta.attrs["tus_model_mode"] = tus_model_spec.mode
                        meta.attrs["tus_mode"] = tus_model_spec.tus_mode_label
                        meta.attrs["tus_semantics"] = tus_model_spec.tus_semantics
                        meta.attrs["effective_targets_json"] = _json_dumps_safe(effective_targets)
                        meta.attrs["effective_targets"] = meta.attrs["effective_targets_json"]
                        meta.attrs["position_source"] = str(
                            pressure_summary_by_type.get(
                                "_position_source",
                                TUS_POSITION_SOURCE_REAL_HDF5,
                            )
                        )
                        meta.attrs["gid_position_alignment"] = str(
                            pressure_summary_by_type.get(
                                "_gid_position_alignment",
                                TUS_GID_POSITION_ALIGNMENT,
                            )
                        )
                        meta.attrs["position_summary_by_type_json"] = _json_dumps_safe(
                            pressure_summary_by_type.get("_position_summary_by_type", {})
                        )
                        meta.attrs["placement_gid_alignment_by_type_json"] = _json_dumps_safe(
                            pressure_summary_by_type.get("_placement_gid_alignment_by_type", {})
                        )
                        meta.attrs["n_stim_cells_by_type_json"] = _json_dumps_safe(
                            {k: len(v) for k, v in stimulated_gids_by_type.items()}
                        )
                        meta.attrs["n_stim_cells_by_type"] = meta.attrs["n_stim_cells_by_type_json"]
                        meta.attrs["n_stim_families_json"] = _json_dumps_safe(family_counts)
                        meta.attrs["pressure_summary_by_type_json"] = _json_dumps_safe(pressure_summary_by_type)
                        meta.attrs["pressure_summary_by_type"] = meta.attrs["pressure_summary_by_type_json"]
                        meta.attrs["tus_metadata_audit_json"] = _json_dumps_safe(tus_metadata_audit)
                        meta.attrs["tus_direct_drive_by_type_json"] = _json_dumps_safe(
                            tus_metadata_audit.get("direct_drive_by_type", {})
                        )
                        meta.attrs["tus_pressure_range_by_type_json"] = _json_dumps_safe(
                            tus_metadata_audit.get("pressure_range_by_type", {})
                        )
                        meta.attrs["tus_current_amplitude_range_by_type_json"] = _json_dumps_safe(
                            tus_metadata_audit.get("current_amplitude_range_by_type", {})
                        )
                        meta.attrs["pc_bidirectional_response_by_type_json"] = _json_dumps_safe(
                            tus_metadata_audit.get("pc_bidirectional_response_by_type", {})
                        )
                        meta.attrs["pc_bidirectional_response_table_json"] = _json_dumps_safe(
                            pc_bidirectional_table
                            if tus_model_spec.mode == "pc_bidirectional"
                            else {}
                        )
                        meta.attrs["pc_sonic_lookup_path"] = str(
                            pressure_summary_by_type.get("_pc_sonic_lookup_path", "")
                        )
                        meta.attrs["pc_sonic_lookup_sha256"] = str(
                            pressure_summary_by_type.get("_pc_sonic_lookup_sha256", "")
                        )
                        meta.attrs["pc_sonic_lookup_manifest_path"] = str(
                            pressure_summary_by_type.get("_pc_sonic_lookup_manifest_path", "")
                        )
                        meta.attrs["pc_sonic_validated_suppression_current_scale"] = float(
                            TUS_CONFIG.get("pc_sonic_validated_suppression_current_scale", 1.0)
                        )
                        meta.attrs["pc_sonic_validated_suppression_adapter_mode"] = str(
                            TUS_CONFIG.get(
                                "pc_sonic_validated_suppression_adapter_mode",
                                "adaptive_hyperpolarizing",
                            )
                        )
                        meta.attrs["pc_sonic_validated_suppression_recovery_current_pA"] = float(
                            TUS_CONFIG.get(
                                "pc_sonic_validated_suppression_recovery_current_pA",
                                0.0,
                            )
                        )
                        meta.attrs["pc_sonic_validated_suppression_negative_phase_fraction"] = float(
                            TUS_CONFIG.get(
                                "pc_sonic_validated_suppression_negative_phase_fraction",
                                1.0,
                            )
                        )
                        meta.attrs["pc_sonic_lookup_response_by_type_json"] = _json_dumps_safe(
                            tus_metadata_audit.get("pc_bidirectional_response_by_type", {})
                            if tus_model_spec.mode == "pc_bidirectional_lookup"
                            else {}
                        )
                        meta.attrs["tus_stimulus_timing_json"] = _json_dumps_safe(
                            tus_metadata_audit.get("stimulus_timing", {})
                        )
                        meta.attrs["tus_targeting_summary_json"] = _json_dumps_safe(
                            tus_metadata_audit.get("targeting_summary", {})
                        )
                        meta.attrs["prf_hz"] = float(TUS_CONFIG.get("prf_hz", 0) or 0)
                        meta.attrs["duty_cycle"] = float(TUS_CONFIG.get("duty_cycle", 0) or 0)
                        meta.attrs["carrier_freq_hz"] = float(TUS_CONFIG.get("carrier_freq_hz", 0) or 0)
                        meta.attrs["tus_max_pressure_kpa"] = float(TUS_CONFIG.get("tus_max_pressure_kpa", 0) or 0)
                        meta.attrs["pressure_kpa"] = meta.attrs["tus_max_pressure_kpa"]
                        meta.attrs["nice_p_thresh_kpa"] = float(TUS_CONFIG.get("nice_p_thresh_kpa", 0) or 0)
                        meta.attrs["beam_fwhm_lateral_um"] = float(TUS_CONFIG.get("beam_fwhm_lateral_um", 0) or 0)
                        meta.attrs["beam_fwhm_axial_um"] = float(TUS_CONFIG.get("beam_fwhm_axial_um", 0) or 0)
                        meta.attrs["focus_mode"] = str(TUS_CONFIG.get("focus_mode", "unknown"))
                        meta.attrs["pressure_bin_step_kpa"] = float(TUS_CONFIG.get("pressure_bin_step_kpa", 0) or 0)
                        meta.attrs["pressure_bin_amplitude_mode"] = str(
                            TUS_CONFIG.get("pressure_bin_amplitude_mode", "bin_midpoint")
                        )
                        meta.attrs["mi_estimate"] = float(acoustic_indices["mi_estimate"])
                        meta.attrs["i_sppa_water_est_w_cm2"] = float(acoustic_indices["i_sppa_water_est_w_cm2"])
                        meta.attrs["i_spta_water_est_w_cm2"] = float(acoustic_indices["i_spta_water_est_w_cm2"])
                        meta.attrs["mechanical_index"] = meta.attrs["mi_estimate"]
                        meta.attrs["isppa_w_cm2"] = meta.attrs["i_sppa_water_est_w_cm2"]
                        meta.attrs["ispta_w_cm2"] = meta.attrs["i_spta_water_est_w_cm2"]
                        meta.attrs["sonic_surrogate_profiles_json"] = _json_dumps_safe(
                            {}
                            if tus_model_spec.tus_model == "dn_mechanistic_conductance"
                            else build_sonic_surrogate_profiles(tus_model_spec.mode, TUS_CONFIG)
                        )
                        meta.attrs["mechanistic_runtime_json"] = _json_dumps_safe(
                            mechanistic_runtime_metadata
                        )
                        meta.attrs["mechanistic_model_switches_json"] = _json_dumps_safe(
                            mechanistic_model_switches
                        )
                        meta.attrs["mechanistic_i_stim_port_used"] = bool(
                            mechanistic_runtime_metadata.get("i_stim_port_used", False)
                        )
                        meta.attrs["mechanistic_protocol_path"] = str(
                            TUS_CONFIG.get("dn_tus_protocol_path")
                            or TUS_CONFIG.get("mechanistic_protocol_path")
                            or TUS_CONFIG.get("stimulation_config")
                            or TUS_CONFIG.get("protocol_asset")
                            or ""
                        )
                        meta.attrs["normal_v2_canonical_scaffold_path"] = str(
                            canonical_scaffold_guard_path or ""
                        )
                        meta.attrs["normal_v2_canonical_scaffold_sha256"] = str(
                            canonical_scaffold_guard_sha256
                        )
                        meta.attrs["sonic_sonophore_radius_nm"] = float(
                            TUS_CONFIG.get("sonic_sonophore_radius_nm", 0.0) or 0.0
                        )
                        meta.attrs["sonic_pc_gain_pA_per_kpa"] = float(
                            TUS_CONFIG.get("sonic_pc_gain_pA_per_kpa", 0.0) or 0.0
                        )
                        meta.attrs["sonic_dn_gain_pA_per_kpa"] = float(
                            TUS_CONFIG.get("sonic_dn_gain_pA_per_kpa", 0.0) or 0.0
                        )
                        meta.attrs["sonic_pc_bias_pA"] = float(
                            TUS_CONFIG.get("sonic_pc_bias_pA", 0.0) or 0.0
                        )
                        meta.attrs["sonic_dn_bias_pA"] = float(
                            TUS_CONFIG.get("sonic_dn_bias_pA", 0.0) or 0.0
                        )
                        meta.attrs["sonic_calibration_source"] = str(
                            TUS_CONFIG.get("sonic_calibration_source", "unknown")
                        )
                        if sonic_calibration is not None:
                            meta.attrs["sonic_calibration_json"] = _json_dumps_safe(sonic_calibration)
                        if focus_center is not None:
                            meta.attrs["focus_center"] = focus_center
                            meta.attrs["focus_center_um"] = focus_center
                        meta.attrs["stim_start"] = float(TUS_CONFIG["stim_start"])
                        meta.attrs["stim_stop"] = float(TUS_CONFIG["stim_stop"])
                    else:
                        meta.attrs["tus_mode"] = "basal_only"

                    grp_rec = f.create_group("recorders")
                    recorders = []
                    for node in nest.GetNodes():
                        m = node.get("model")
                        if "recorder" in m or "multimeter" in m:
                            recorders.append((node.get("global_id"), m))

                    if not recorders:
                        raise RuntimeError("No recorders found; refusing to emit empty result file.")

                    for rec_id, rec_model in recorders:
                        try:
                            target_nc = nest.NodeCollection([rec_id])
                            conn_nodes = []
                            if "spike_recorder" in rec_model:
                                conns = nest.GetConnections(target=target_nc)
                                if conns:
                                    conn_nodes = list(conns.sources())
                            elif "multimeter" in rec_model:
                                conns = nest.GetConnections(source=target_nc)
                                if conns:
                                    conn_nodes = list(conns.targets())

                            source_label = "unknown"
                            if conn_nodes:
                                try:
                                    first_node = conn_nodes[0]
                                    found_type = None
                                    for t_name, gids in type_to_gids.items():
                                        if first_node in gids:
                                            found_type = t_name
                                            break

                                    if found_type:
                                        source_label = found_type
                                    else:
                                        raw_model = nest.NodeCollection([first_node]).get("model")
                                        source_label = raw_model[0] if isinstance(raw_model, (list, tuple)) else raw_model
                                except Exception:
                                    pass

                            v2_labels = {
                                "dn_excitatory_glutamatergic",
                                "dn_inhibitory_nucleo_olivary",
                                "dn_inhibitory_local",
                            }
                            if source_label not in v2_labels:
                                for key in ["Purkinje", "DN_Excitatory", "DN_Inhibitory", "IO", "Granule", "Golgi", "Stellate", "Basket", "Mossy"]:
                                    if key.lower() in source_label.lower().replace("_", ""):
                                        source_label = key
                                        break

                            r_name = f"{source_label}_{rec_id}_{rec_model}"
                            status = target_nc.get("events")
                            if not status:
                                continue

                            ds = grp_rec.create_group(r_name)
                            ds.attrs["recorded_neuron_ids"] = np.asarray(conn_nodes, dtype=np.int64)
                            ds.attrs["recording_start_ms"] = float(target_nc.get("start"))
                            ds.attrs["recording_stop_ms"] = min(float(target_nc.get("stop")), float(sim_duration))
                            ds.create_dataset("times", data=status["times"], compression="gzip")
                            ds.create_dataset("senders", data=status["senders"], compression="gzip")

                            if "multimeter" in rec_model:
                                for key in status.keys():
                                    if key not in ["times", "senders"]:
                                        ds.create_dataset(key, data=status[key], compression="gzip")
                                print(f"   💾 [Analog] Saved {r_name} ({len(status['times'])} pts)")
                            else:
                                print(f"   💾 [Spikes] Saved {r_name} ({len(status['times'])} evts)")
                        except Exception as e:
                            raise RuntimeError(f"Failed to save recorder {rec_id}: {e}") from e

                _replace_cross_device_safe(tmp_output_path, run_output_path)
                _wait_for_h5_ready(run_output_path)
                manifest_outputs = [run_output_path]
                if n_runs > 1 and representative_canonical:
                    os.makedirs(os.path.dirname(canonical_output_path) or ".", exist_ok=True)
                    fd_canonical, canonical_tmp_path = tempfile.mkstemp(
                        prefix="run_batch_tus_canonical_",
                        suffix=".h5",
                        dir="/tmp",
                    )
                    os.close(fd_canonical)
                    if os.path.exists(canonical_tmp_path):
                        os.remove(canonical_tmp_path)
                    shutil.copy2(run_output_path, canonical_tmp_path)
                    _replace_cross_device_safe(canonical_tmp_path, canonical_output_path)
                    _wait_for_h5_ready(canonical_output_path)
                    manifest_outputs.append(canonical_output_path)

                append_manifest_entry(
                    module=module_name,
                    stage="simulation",
                    inputs=[hdf5_file],
                    outputs=manifest_outputs,
                    parameters={
                        "tus_enabled": tus_enabled,
                        "tus_model": tus_model_spec.tus_model if tus_enabled else "basal_only",
                        "tus_model_mode": tus_model_spec.mode if tus_enabled else "basal_only",
                        "tus_mode_label": tus_model_spec.tus_mode_label if tus_enabled else "basal_only",
                        "tus_semantics": tus_model_spec.tus_semantics if tus_enabled else "basal_only",
                        "tus_intervention_label": tus_intervention_label,
                        "tus_effect_claim_scope": tus_effect_claim_scope,
                        "network_calibration_overlay_enabled": bool(
                            network_calibration_overlay_enabled
                        ),
                        "params_source_path": params_source_path,
                        "params_source_sha256": params_source_sha256,
                        "position_source": (
                            pressure_summary_by_type.get(
                                "_position_source",
                                TUS_POSITION_SOURCE_REAL_HDF5,
                            )
                            if tus_enabled
                            else "not_applicable"
                        ),
                        "gid_position_alignment": (
                            pressure_summary_by_type.get(
                                "_gid_position_alignment",
                                TUS_GID_POSITION_ALIGNMENT,
                            )
                            if tus_enabled
                            else "not_applicable"
                        ),
                        "mechanistic_runtime": mechanistic_runtime_metadata,
                        "mechanistic_model_switches": mechanistic_model_switches,
                        "mechanistic_protocol_path": (
                            TUS_CONFIG.get("dn_tus_protocol_path")
                            or TUS_CONFIG.get("mechanistic_protocol_path")
                            or TUS_CONFIG.get("stimulation_config")
                            or TUS_CONFIG.get("protocol_asset")
                            or ""
                        ),
                        "normal_v2_canonical_scaffold_path": str(
                            canonical_scaffold_guard_path or ""
                        ),
                        "normal_v2_canonical_scaffold_sha256": canonical_scaffold_guard_sha256,
                        "sonic_calibration_source": TUS_CONFIG.get("sonic_calibration_source", "unknown")
                        if tus_enabled else "basal_only",
                        "effective_targets": effective_targets,
                        "search_pattern": TUS_CONFIG["search_pattern"],
                        "selected_hdf5": selected_hdf5,
                        "sim_duration_ms": TUS_CONFIG["sim_duration"],
                        "carrier_freq_hz": TUS_CONFIG.get("carrier_freq_hz", 0.0),
                        "prf_hz": TUS_CONFIG.get("prf_hz", 0.0),
                        "duty_cycle": TUS_CONFIG.get("duty_cycle", 0.0),
                        "tus_max_pressure_kpa": TUS_CONFIG.get("tus_max_pressure_kpa", 0.0),
                        "pressure_bin_amplitude_mode": TUS_CONFIG.get(
                            "pressure_bin_amplitude_mode", "bin_midpoint"
                        ),
                        "sim_param_overrides": TUS_CONFIG.get("sim_param_overrides") or {},
                        "n_runs": n_runs,
                        "seed_base": seed_base,
                        "seed_python": seed_python,
                        "seed_nest": seed_nest,
                        "run_index": run_index,
                    },
                    notes={
                        "run_id": run_id,
                        "count_connected": _count_connected,
                        "pressure_summary_by_type": pressure_summary_by_type,
                        "tus_metadata_audit": tus_metadata_audit,
                        "position_summary_by_type": pressure_summary_by_type.get(
                            "_position_summary_by_type", {}
                        ),
                        "canonical_output_h5": canonical_output_path,
                        "representative_canonical": representative_canonical,
                    },
                )
                results.append(
                    {
                        "run_id": run_id,
                        "run_index": run_index,
                        "n_runs_total": n_runs,
                        "seed_base": seed_base,
                        "seed_python": seed_python,
                        "seed_nest": seed_nest,
                        "input_hdf5": hdf5_file,
                        "output_h5": run_output_path,
                        "canonical_output_h5": canonical_output_path,
                        "is_canonical_representative": representative_canonical,
                        "tus_enabled": tus_enabled,
                        "tus_model": tus_model_spec.tus_model if tus_enabled else "basal_only",
                        "tus_model_mode": tus_model_spec.mode if tus_enabled else "basal_only",
                        "tus_intervention_label": tus_intervention_label,
                        "network_calibration_overlay_enabled": bool(
                            network_calibration_overlay_enabled
                        ),
                    }
                )
                print("✅ Done.")

            except Exception as e:
                for cleanup_path in (tmp_output_path, canonical_tmp_path):
                    if cleanup_path and os.path.exists(cleanup_path):
                        try:
                            os.remove(cleanup_path)
                        except OSError:
                            pass
                raise RuntimeError(
                    "Simulation failed for "
                    f"{hdf5_file} [run {run_index}/{n_runs}, seed_python={seed_python}, seed_nest={seed_nest}]: {e}"
                ) from e
            finally:
                try:
                    nest.ResetKernel()
                except Exception:
                    pass
                for local_name in ("adapter", "scaffold", "sim_config"):
                    if local_name in locals():
                        try:
                            del locals()[local_name]
                        except Exception:
                            pass
                gc.collect()
                if canonical_scaffold_guard_path is not None:
                    verify_canonical_scaffold_hash(
                        canonical_scaffold_guard_path,
                        canonical_scaffold_guard_sha256,
                    )

    return results

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Batch NEST simulation with optional TUS injection. Basal mode runs all *.hdf5; TUS mode runs ONLY the selected hdf5."
    )
    parser.add_argument(
        "--tus",
        dest="tus_enabled",
        action="store_true",
        help="开启 TUS 注入（若匹配多个 *.hdf5 且未指定 --hdf5，将直接失败退出）",
    )
    parser.add_argument(
        "--basal",
        dest="tus_enabled",
        action="store_false",
        help="关闭 TUS（默认）。将对当前目录下所有 *.hdf5 运行 nest_basal_activity。",
    )
    parser.set_defaults(tus_enabled=None)
    parser.add_argument(
        "--hdf5",
        dest="selected_hdf5",
        default=None,
        help="当开启 TUS 时，指定要刺激的唯一 .hdf5（相对/绝对路径均可）",
    )
    parser.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="仅打印将选择的 hdf5 和输出路径，不实际运行 NEST 仿真（用于快速确认选择逻辑）",
    )
    parser.add_argument(
        "--n-runs",
        dest="n_runs",
        type=int,
        default=None,
        help="独立重复运行次数。n>1 时会输出 repeats/*.h5，并将 run001 复制为 canonical 文件。",
    )
    parser.add_argument(
        "--seed-base",
        dest="seed_base",
        type=int,
        default=None,
        help="重复运行的基础随机种子。每个 run 会派生唯一的 python/NEST 种子对。",
    )
    parser.add_argument(
        "--tus-model",
        dest="tus_model",
        default=None,
        choices=list(VALID_TUS_MODELS),
        help="TUS 机制抽象：当前仅保留 sonic_surrogate，即 NICE/SONIC surrogate current injection。",
    )
    parser.add_argument(
        "--tus-surrogate-mode",
        dest="tus_surrogate_mode",
        default=None,
        choices=list(VALID_TUS_SURROGATE_MODES),
        help=(
            "SONIC surrogate 模式：pc_dominant=Purkinje 主导；"
            "pc_bidirectional=PC 参数响应双向探索分支；"
            "direct_dentate=DN 直接 surrogate 抑制；combined=PC 与 DN 同时调制。"
        ),
    )
    args = parser.parse_args()

    # 命令行优先级高于脚本内默认配置
    if args.tus_enabled is not None:
        TUS_CONFIG["tus_enabled"] = bool(args.tus_enabled)
    if args.selected_hdf5 is not None:
        TUS_CONFIG["selected_hdf5"] = args.selected_hdf5
    TUS_CONFIG["dry_run"] = bool(getattr(args, "dry_run", False))
    if getattr(args, "n_runs", None) is not None:
        TUS_CONFIG["n_runs"] = int(args.n_runs)
    if getattr(args, "seed_base", None) is not None:
        TUS_CONFIG["seed_base"] = int(args.seed_base)

    selected_tus_model = normalize_tus_model(
        getattr(args, "tus_model", None)
        or os.getenv("TUS_MODEL")
        or TUS_CONFIG.get("tus_model", "sonic_biophysical_lookup")
    )
    TUS_CONFIG["tus_model"] = selected_tus_model

    surrogate_mode_raw = (
        str(args.tus_surrogate_mode)
        if getattr(args, "tus_surrogate_mode", None) is not None
        else (
            os.getenv("TUS_SURROGATE_MODE")
            or TUS_CONFIG.get("tus_surrogate_mode")
            or "pc_bidirectional_lookup"
        )
    )
    TUS_CONFIG["tus_surrogate_mode"] = normalize_tus_mode(selected_tus_model, surrogate_mode_raw)
    run_in_paper_results_context("run_batch_tus_cli", run_tus_simulation)
