#!/usr/bin/env python3
"""
auto_tune.py — 齿状核网络全自动参数调优脚本
=============================================
NEST 3.8.0 Robust Version: Batch extraction + Fingerprint ID + Surgical Ablation.
"""

# Runtime compatibility is applied explicitly by dn_sca_tus.simulation.runner.

import os
import json
import time
import copy
import logging
import warnings
import contextlib
import argparse
import subprocess
from datetime import datetime
from pathlib import Path

import numpy as np

# ── 常量 ──
PROJECT_DIR = Path(__file__).resolve().parent
YAML_FILE = PROJECT_DIR / "dentate_nucleus_20260107.yaml"
HDF5_FILE = PROJECT_DIR / "dentate_nucleus_20260107.hdf5"
TUNING_DIR = PROJECT_DIR / "results" / "tuning"
BEST_PARAMS_FILE = TUNING_DIR / "best_params.json"

SIM_DURATION_MS = 1500.0      
TRANSIENT_MS    = 800.0       
ANALYSIS_WINDOW = 400.0       
NEST_RESOLUTION = 0.1

# 目标发放率范围 (User updated: 2026-03-12)
TARGETS = {
    "dn_excitatory_glutamatergic": (30.0, 50.0),
    "dn_inhibitory_gabaergic":     (10.0, 20.0),
    "purkinje_cell":               (50.0, 60.0),
    "io":                          (0.0,  10.0),
}

# GID 识别签名
SIGNATURES = {
    "dn_inhibitory_gabaergic":     {"C_m": (45.0,  0.5),  "V_reset": (-70.0, 0.1)},
    "dn_inhibitory_nucleo_olivary": {"C_m": (56.0, 0.5), "V_reset": (-55.0, 0.1)},
    "dn_inhibitory_local":          {"C_m": (45.0, 0.5), "V_reset": (-70.0, 0.1)},
    "dn_excitatory_glutamatergic": {"C_m": (142.0, 0.5),  "V_reset": (-68.0, 0.1)},
    "io":                          {"C_m": (200.0, 0.5),  "V_reset": (-45.0, 0.1)},
    "purkinje_cell":               {"C_m": (334.0, 0.5),  "V_reset": (-69.0, 0.1)},
}

# ── 默认参数 [SURGICAL ABLATION VERSION] ──
DEFAULT_PARAMS = {
    "I_e__dn_excitatory_glutamatergic": 83.0,
    "I_e__dn_inhibitory_gabaergic":     180.0,
    "I_e__purkinje_cell":               710.0,
    "I_e__io":                          -250.0,
    "w__mossy_fibers_to_dn_excitatory_glutamatergic": 1.5,
    "w__mossy_fibers_to_dn_inhibitory_gabaergic":     1.5,
    "w__mossy_fibers_to_purkinje":                    0.5,
    "w__io_to_purkinje":                              30.0,
    "w__purkinje_to_dn_excitatory_glutamatergic":     -0.8, # Further reduce inhibition
    "w__purkinje_to_dn_inhibitory_gabaergic":         -0.1,
    "w__dn_gabaergic_to_excitatory":       -0.02,
    "w__dn_gabaergic_to_gabaergic":        -1.5,
    "w__dn_excitatory_to_inhibitory":      0.4,
    "w__dn_rim_excitatory_to_excitatory":  0.4,
    "rate__background_noise_full":          15.0,
    "rate__dn_e_poisson_excitation_full":   18.0,
    "rate__io_poisson_input_full":          0.1,    # Drastically reduce to hit 0-10Hz
    "w__io_to_dn_excitatory_glutamatergic": 0.4,
    "w__io_to_dn_inhibitory_gabaergic":     0.5,
    "w__dn_inhibitory_gabaergic_to_io":     -0.045,
}

DEFAULT_READBACK_TOLERANCE = 1e-6
DEFAULT_READBACK_VALIDATION_TARGETS = {
    "I_e__dn_excitatory_glutamatergic": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "I_e__dn_inhibitory_gabaergic": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "I_e__purkinje_cell": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "I_e__io": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "w__purkinje_to_dn_excitatory_glutamatergic": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "w__purkinje_to_dn_inhibitory_gabaergic": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "w__dn_gabaergic_to_excitatory": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "w__dn_rim_excitatory_to_excitatory": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "w__io_to_dn_excitatory_glutamatergic": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "w__io_to_dn_inhibitory_gabaergic": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "w__mossy_fibers_to_dn_excitatory_glutamatergic": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "w__mossy_fibers_to_dn_inhibitory_gabaergic": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "rate__background_noise_full": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "rate__dn_e_poisson_excitation_full": {"tolerance": DEFAULT_READBACK_TOLERANCE},
    "rate__io_poisson_input_full": {"tolerance": DEFAULT_READBACK_TOLERANCE},
}

def _ts(): return datetime.now().strftime("%H:%M:%S")
def _log(msg): print(f"[{_ts()}] [NEST38_ROBUST] {msg}", flush=True)

def _suppress_fds(enabled=False):
    @contextlib.contextmanager
    def manage():
        if not enabled: yield; return
        devnull = os.open(os.devnull, os.O_WRONLY)
        old_out, old_err = os.dup(1), os.dup(2)
        try:
            os.dup2(devnull, 1); os.dup2(devnull, 2); yield
        finally:
            os.dup2(old_out, 1); os.dup2(old_err, 2); os.close(old_out); os.close(old_err); os.close(devnull)
    return manage()

def _import_nest():
    with _suppress_fds(): import nest
    return nest

def map_gids_by_signature(nest, cell_types=None):
    all_nodes = nest.GetNodes()
    n_total = len(all_nodes)
    selected_signatures = {
        key: value for key, value in SIGNATURES.items()
        if cell_types is None or key in set(cell_types)
    }
    type_to_gids = {k: [] for k in selected_signatures}
    if cell_types is None or "mossy_fibers" in set(cell_types):
        type_to_gids["mossy_fibers"] = []
    _log(f"Scanning {n_total} nodes via batch extraction...")
    
    try: gids = all_nodes.tolist()
    except: gids = [x.tolist()[0] if hasattr(x, "tolist") else int(x) for x in list(all_nodes)]
    
    models = all_nodes.get("model")
    if isinstance(models, str): models = [models]
    try: cms = all_nodes.get("C_m")
    except: cms = [None] * n_total
    if isinstance(cms, (float, int)): cms = [cms]
    try: vrs = all_nodes.get("V_reset")
    except: vrs = [None] * n_total
    if isinstance(vrs, (float, int)): vrs = [vrs]
    models = [str(m).lower() for m in models]
    non_eglif_models = {}
    for model in models:
        if "eglif" not in model:
            non_eglif_models[model] = non_eglif_models.get(model, 0) + 1
    if non_eglif_models:
        _log(f"Non-EGLIF node models: {non_eglif_models}")
    
    found_eglif = 0
    for i in range(n_total):
        if "mossy_fibers" in type_to_gids and ("mossy" in models[i] or models[i] in {"spike_generator", "parrot_neuron"}):
            type_to_gids["mossy_fibers"].append(int(gids[i]))
            continue
        if "eglif" not in models[i]: continue
        found_eglif += 1
        cm = cms[i] if cms[i] is not None else -1e9
        vr = vrs[i] if vrs[i] is not None else -1e9
        for t, spec in selected_signatures.items():
            match = True
            if "C_m" in spec:
                val, tol = spec["C_m"]
                if abs(cm - val) > tol: match = False
            if match and "V_reset" in spec:
                val, tol = spec["V_reset"]
                if abs(vr - val) > tol: match = False
            if match:
                type_to_gids[t].append(int(gids[i]))
                break
    # Fallback: If any essential type is missing, try matching by model name
    essentials = [name for name in ("purkinje_cell", "io", "dn_excitatory_glutamatergic") if name in type_to_gids]
    missing = [t for t in essentials if not type_to_gids[t]]
    if missing:
        _log(f"  ⚠️ Signature mapping failed for {missing}. Trying name-based mapping...")
        for i in range(n_total):
            m = models[i]
            for t in missing:
                if t in m:
                    type_to_gids[t].append(int(gids[i]))
                    # We don't break, multiple matches might exist (though unlikely for types)
    
    _log(f"Found {found_eglif} eglif models.")
    for t, g in type_to_gids.items(): _log(f"  Mapped {t}: {len(g)} gids")
    return type_to_gids

def _safe_mean(values):
    try:
        if isinstance(values, np.ndarray):
            if values.size == 0:
                return None
            out = float(np.mean(values.astype(float)))
            return out if np.isfinite(out) else None
        if isinstance(values, (list, tuple)):
            if len(values) == 0:
                return None
            out = float(np.mean([float(v) for v in values]))
            return out if np.isfinite(out) else None
        out = float(values)
        return out if np.isfinite(out) else None
    except Exception:
        return None


def _filter_receptor(connections, receptor: int):
    try:
        values = np.asarray(connections.get("receptor"))
        if values.ndim == 0:
            return connections if int(values) == receptor else connections[:0]
        indices = np.flatnonzero(values == receptor).tolist()
        return connections[indices] if indices else connections[:0]
    except Exception:
        return connections


def _to_finite_float(value):
    try:
        out = float(value)
    except Exception:
        return None
    return out if np.isfinite(out) else None


def _coerce_node_id(node):
    try:
        if hasattr(node, "tolist"):
            node = node.tolist()
        if isinstance(node, np.ndarray):
            if node.size == 0:
                return None
            node = node.flat[0]
        if isinstance(node, (list, tuple)):
            if len(node) == 0:
                return None
            node = node[0]
        return int(node)
    except Exception:
        return None


def _normalize_validation_targets(validation_targets):
    if validation_targets is None:
        return copy.deepcopy(DEFAULT_READBACK_VALIDATION_TARGETS)
    if not isinstance(validation_targets, dict):
        return copy.deepcopy(DEFAULT_READBACK_VALIDATION_TARGETS)
    norm = {}
    for key, spec in validation_targets.items():
        if spec is False:
            continue
        target = {"tolerance": DEFAULT_READBACK_TOLERANCE}
        if isinstance(spec, dict):
            tol = spec.get("tolerance", spec.get("tol", DEFAULT_READBACK_TOLERANCE))
            try:
                target["tolerance"] = float(tol)
            except Exception:
                target["tolerance"] = DEFAULT_READBACK_TOLERANCE
            if "expected" in spec:
                try:
                    target["expected"] = float(spec["expected"])
                except Exception:
                    pass
        elif isinstance(spec, (int, float)):
            target["expected"] = float(spec)
        norm[str(key)] = target
    return norm


def _identify_poisson_target_nodes(nest):
    target_to_nodes = {
        "background_noise_full": set(),
        "dn_e_poisson_excitation_full": set(),
        "io_poisson_input_full": set(),
    }
    try:
        p_nodes = nest.GetNodes(properties={"model": "poisson_generator"})
        p_rates = p_nodes.get("rate")
        if isinstance(p_rates, (float, int)):
            p_rates = [p_rates]
    except Exception:
        return target_to_nodes

    for i, node in enumerate(p_nodes):
        node_id = _coerce_node_id(node)
        if node_id is None:
            continue
        try:
            r_val = round(float(p_rates[i]), 1)
        except Exception:
            continue
        node_nc = nest.NodeCollection([node_id])
        if r_val == 15.0:
            try:
                conns = nest.GetConnections(source=node_nc)
                if len(conns) > 0:
                    avg_w = _safe_mean(conns.get("weight"))
                    if avg_w is None:
                        continue
                    if abs(avg_w - 1.0) < 0.1:
                        target_to_nodes["background_noise_full"].add(node_id)
                    elif abs(avg_w - 0.15) < 0.05:
                        target_to_nodes["dn_e_poisson_excitation_full"].add(node_id)
            except Exception:
                continue
        elif r_val == 13.0:
            target_to_nodes["io_poisson_input_full"].add(node_id)
    return target_to_nodes


def _apply_param_overrides(nest, type_to_gids, params, enable_readback_validation: bool = False, validation_targets: dict | None = None):
    _log("--- Applying Overrides ---")
    stats = {"I_e": 0, "weights": 0, "rates": 0, "cell_params": 0}
    type_to_nc = {k: nest.NodeCollection(list(v)) for k, v in type_to_gids.items() if v}
    applied_i_e_nodes = {}
    applied_cell_param_nodes = {}
    applied_weight_handles = {}
    applied_rate_nodes = {}
    poisson_target_nodes = {}
    
    # [NEW] Surgical Ablation of IO Active Conductances
    if "io" in type_to_nc and "dn_inhibitory_gabaergic" in type_to_nc:
        _log("  [Ablation] Striping IO active conductances (g_VGCC=0, fixing V_reset)...")
        io_nc = type_to_nc["io"]
        try:
            io_nc.set(g_VGCC=0.0, V_reset=-60.0) # Turn off calcium, widen threshold
        except: pass

    # 1. I_e
    for k, v in params.items():
            if k.startswith("I_e__"):
                target = k[5:]
                nc = type_to_nc.get(target)
                if nc:
                    val = float(v)
                    _log(f"  [Override] Setting I_e for {target} to {val}")
                    try:
                        nc.set(I_e=val)
                        applied_i_e_nodes[k] = list(type_to_gids.get(target, []))
                        stats["I_e"] += 1
                    except: pass

    # 1b. Intrinsic point-neuron parameters.
    # Format: cell__<cell_type>__<nest_parameter>, for targeted mechanism
    # ablations such as PC Ca/AHP and DN_E VGCC/AHP without editing YAML.
    for k, v in params.items():
        if not k.startswith("cell__"):
            continue
        try:
            _, target, param_name = k.split("__", 2)
        except ValueError:
            continue
        nc = type_to_nc.get(target)
        if not nc or not param_name:
            continue
        val = float(v)
        _log(f"  [Override] Setting {param_name} for {target} to {val}")
        try:
            nc.set(**{param_name: val})
            applied_cell_param_nodes[k] = list(type_to_gids.get(target, []))
            stats["cell_params"] += 1
        except Exception as exc:
            _log(f"  ⚠️ Cell parameter override failed for {k}: {exc}")

    # 2. Weights
    CONN_MAP = {
        "mossy_fibers_to_dn_excitatory_glutamatergic":      ("mossy_fibers", "dn_excitatory_glutamatergic"),
        "mossy_fibers_to_dn_excitatory_glutamatergic_slow": ("mossy_fibers", "dn_excitatory_glutamatergic"),
        "mossy_fibers_to_dn_inhibitory_gabaergic":          ("mossy_fibers", "dn_inhibitory_gabaergic"),
        "mossy_fibers_to_dn_inhibitory_nucleo_olivary":     ("mossy_fibers", "dn_inhibitory_nucleo_olivary"),
        "mossy_fibers_to_dn_inhibitory_local":              ("mossy_fibers", "dn_inhibitory_local"),
        "mossy_fibers_to_purkinje":                         ("mossy_fibers", "purkinje_cell"),
        "io_to_purkinje":                                   ("io", "purkinje_cell"),
        "io_to_dn_excitatory_glutamatergic":                ("io", "dn_excitatory_glutamatergic"),
        "io_to_dn_inhibitory_gabaergic":                    ("io", "dn_inhibitory_gabaergic"),
        "io_to_dn_inhibitory_nucleo_olivary":               ("io", "dn_inhibitory_nucleo_olivary"),
        "io_to_dn_inhibitory_local":                        ("io", "dn_inhibitory_local"),
        "io_to_io":                                         ("io", "io"),
        "purkinje_to_dn_excitatory_glutamatergic":          ("purkinje_cell", "dn_excitatory_glutamatergic"),
        "purkinje_to_dn_inhibitory_gabaergic":              ("purkinje_cell", "dn_inhibitory_gabaergic"),
        "purkinje_to_dn_inhibitory_nucleo_olivary":         ("purkinje_cell", "dn_inhibitory_nucleo_olivary"),
        "purkinje_to_dn_inhibitory_local":                  ("purkinje_cell", "dn_inhibitory_local"),
        "dn_excitatory_to_inhibitory":                      ("dn_excitatory_glutamatergic", "dn_inhibitory_gabaergic"),
        "dn_excitatory_to_inhibitory_local":                ("dn_excitatory_glutamatergic", "dn_inhibitory_local"),
        "dn_excitatory_to_inhibitory_nucleo_olivary":       ("dn_excitatory_glutamatergic", "dn_inhibitory_nucleo_olivary"),
        "dn_gabaergic_to_excitatory":                       ("dn_inhibitory_gabaergic", "dn_excitatory_glutamatergic"),
        "dn_inhibitory_local_to_excitatory":                ("dn_inhibitory_local", "dn_excitatory_glutamatergic"),
        "dn_inhibitory_local_to_local":                     ("dn_inhibitory_local", "dn_inhibitory_local"),
        "dn_inhibitory_local_to_nucleo_olivary":             ("dn_inhibitory_local", "dn_inhibitory_nucleo_olivary"),
        "dn_gabaergic_to_gabaergic":                        ("dn_inhibitory_gabaergic", "dn_inhibitory_gabaergic"),
        "dn_rim_excitatory_to_excitatory":                  ("dn_excitatory_glutamatergic", "dn_excitatory_glutamatergic"),
        "dn_inhibitory_gabaergic_to_io":                    ("dn_inhibitory_gabaergic", "io"),
        "dn_inhibitory_nucleo_olivary_to_io":               ("dn_inhibitory_nucleo_olivary", "io"),
    }
    for k, v in params.items():
        if k.startswith("w__"):
            name = k[len("w__"):]
            if name in CONN_MAP:
                src_n, tgt_n = CONN_MAP[name]
                src, tgt = type_to_nc.get(src_n), type_to_nc.get(tgt_n)
                if src and tgt:
                    try:
                        c = nest.GetConnections(source=src, target=tgt)
                        if len(c) > 0:
                            if "mossy_fibers_to_dn_excitatory_glutamatergic" in name:
                                # NEST exposes the configured receptor_type one
                                # below the YAML receptor ids for this model.
                                rt = 2 if "slow" in name else 0
                                sub = _filter_receptor(c, rt)
                                if len(sub) > 0:
                                    sub.set(weight=float(v))
                                    applied_weight_handles[k] = sub
                                    stats["weights"] += 1
                            else:
                                c.set(weight=float(v))
                                applied_weight_handles[k] = c
                                stats["weights"] += 1
                    except: pass

    # 3. Poisson Rates via Fingerprint
    try:
        poisson_target_nodes = _identify_poisson_target_nodes(nest)
        for k, v in params.items():
            if k.startswith("rate__"):
                target_id = k[6:]
                node_ids = sorted(poisson_target_nodes.get(target_id, set()))
                if node_ids:
                    _log(f"  [Override] Setting rate for {target_id} to {v}")
                    nest.NodeCollection(node_ids).set(rate=float(v))
                    applied_rate_nodes[k] = node_ids
                    stats["rates"] += 1
    except Exception as e:
        _log(f"  ❌ Error during Poisson override: {e}")

    validation_report = {
        "enabled": bool(enable_readback_validation),
        "default_tolerance": DEFAULT_READBACK_TOLERANCE,
        "items": {},
        "summary": {"pass": 0, "warn": 0, "missing": 0},
    }
    if enable_readback_validation:
        targets = _normalize_validation_targets(validation_targets)
        for key, spec in targets.items():
            tol = spec.get("tolerance", DEFAULT_READBACK_TOLERANCE)
            tol = _to_finite_float(tol)
            if tol is None or tol < 0:
                tol = DEFAULT_READBACK_TOLERANCE
            expected = spec.get("expected", params.get(key))
            expected = None if expected is None else _to_finite_float(expected)

            actual_mean = None
            n_items = 0
            if key.startswith("I_e__"):
                target = key[len("I_e__"):]
                node_ids = applied_i_e_nodes.get(key)
                if not node_ids:
                    node_ids = list(type_to_gids.get(target, []))
                if node_ids:
                    n_items = len(node_ids)
                    try:
                        actual_mean = _safe_mean(nest.NodeCollection(node_ids).get("I_e"))
                    except Exception:
                        actual_mean = None
            elif key.startswith("cell__"):
                try:
                    _, target, param_name = key.split("__", 2)
                except ValueError:
                    target, param_name = "", ""
                node_ids = applied_cell_param_nodes.get(key)
                if not node_ids and target:
                    node_ids = list(type_to_gids.get(target, []))
                if node_ids and param_name:
                    n_items = len(node_ids)
                    try:
                        actual_mean = _safe_mean(nest.NodeCollection(node_ids).get(param_name))
                    except Exception:
                        actual_mean = None
            elif key.startswith("w__"):
                handle = applied_weight_handles.get(key)
                if handle is None:
                    conn_name = key[len("w__"):]
                    if conn_name in CONN_MAP:
                        src_name, tgt_name = CONN_MAP[conn_name]
                        src, tgt = type_to_nc.get(src_name), type_to_nc.get(tgt_name)
                        if src and tgt:
                            try:
                                handle = nest.GetConnections(source=src, target=tgt)
                                if "mossy_fibers_to_dn_excitatory_glutamatergic" in conn_name:
                                    rt = 2 if "slow" in conn_name else 0
                                    handle = _filter_receptor(handle, rt)
                            except Exception:
                                handle = None
                if handle is not None:
                    try:
                        n_items = len(handle)
                    except Exception:
                        n_items = 0
                    if n_items > 0:
                        try:
                            actual_mean = _safe_mean(handle.get("weight"))
                        except Exception:
                            actual_mean = None
            elif key.startswith("rate__"):
                target_id = key[len("rate__"):]
                node_ids = applied_rate_nodes.get(key)
                if not node_ids:
                    node_ids = sorted(poisson_target_nodes.get(target_id, set()))
                if node_ids:
                    n_items = len(node_ids)
                    try:
                        rates = nest.NodeCollection(node_ids).get("rate")
                        actual_mean = _safe_mean(rates)
                    except Exception:
                        actual_mean = None

            abs_error = None
            if expected is not None and actual_mean is not None:
                abs_error = abs(actual_mean - expected)
            if expected is None or actual_mean is None or n_items == 0:
                status = "missing"
            elif abs_error <= tol:
                status = "pass"
            else:
                status = "warn"

            validation_report["summary"][status] += 1
            validation_report["items"][key] = {
                "expected": expected,
                "actual_mean": actual_mean,
                "abs_error": abs_error,
                "n_connections_or_nodes": int(n_items),
                "status": status,
            }
            if status != "pass":
                _log(f"  [Readback:{status}] {key}: expected={expected}, actual={actual_mean}, n={n_items}")
        _log(
            "  [Readback] Validation summary: "
            f"pass={validation_report['summary']['pass']}, "
            f"warn={validation_report['summary']['warn']}, "
            f"missing={validation_report['summary']['missing']}"
        )

    if enable_readback_validation:
        stats["readback_validation"] = validation_report
    _log(f"  ✅ Applied: {stats['I_e']} I_e, {stats['weights']} Weights, {stats['rates']} Rates.")
    return stats

def compute_firing_rates(nest, type_to_gids):
    all_nodes = nest.GetNodes()
    mdls = all_nodes.get("model")
    if isinstance(mdls, str): mdls = [mdls]
    gids = list(all_nodes)
    rec_gids = [int(gids[i].tolist()[0] if hasattr(gids[i], "tolist") else gids[i]) for i, m in enumerate(mdls) if "spike_recorder" in str(m).lower()]
    all_spikes = {}
    for r in rec_gids:
        try:
            ev = nest.NodeCollection([r]).get("events")
            ts, ss = np.array(ev["times"]), np.array(ev["senders"])
            mask = (ts >= TRANSIENT_MS) & (ts < TRANSIENT_MS + ANALYSIS_WINDOW)
            for s in ss[mask]:
                s_int = int(s)
                all_spikes[s_int] = all_spikes.get(s_int, 0) + 1
        except: continue
    rates = {}
    for ct, t_gids in type_to_gids.items():
        if not t_gids: rates[ct] = 0.0; continue
        total = sum(all_spikes.get(int(g), 0) for g in t_gids)
        rates[ct] = total / (len(t_gids) * (ANALYSIS_WINDOW / 1000.0))
    return rates

def run_single_sim(params: dict, duration_ms: float = 1500.0) -> dict:
    nest = _import_nest()
    from bsb import from_storage
    from bsb_nest import NestAdapter
    
    import bsb.options
    bsb.options.verbosity = 4
    # [PATCH] Use standard from_storage. The YAML file has been patched locally for BSB 6.
    try:
        from bsb import from_storage
        scaffold = from_storage(str(HDF5_FILE))
    except Exception as e:
        _log(f"  ❌ Standard load failed (trying robust fallback): {e}")
        from bsb.storage import open_storage
        import bsb.config
        storage = open_storage(str(HDF5_FILE))
        # Use bsb canonical way to load configuration from file
        config = bsb.config.parse_configuration_file(str(YAML_FILE))
        scaffold = bsb.Scaffold(config, storage)

    nest.ResetKernel()
    nest.SetKernelStatus({"resolution": NEST_RESOLUTION})
    sim_name = "nest_basal_activity"
    sim_config = scaffold.get_simulation(sim_name)
    sim_config.resolution = NEST_RESOLUTION
    adapter = NestAdapter(scaffold)
    # Fix for bsb-nest 7.x which might have different comm handling
    try:
        if hasattr(adapter, "comm") and adapter.comm is not None:
             adapter.comm._comm = type("Dummy", (), {"Get_rank":lambda *a:0, "Get_size":lambda *a:1, "Barrier":lambda *a:None})()
    except: pass
    _log(f"  - Sim Modules: {sim_config.modules}")
    _log(f"  - Sim Cell Models: {list(sim_config.cell_models.keys())}")
    _log("  - Calling adapter.prepare...")
    with _suppress_fds(): adapter.prepare(sim_config)
    _log("  - Calling map_gids_by_signature...")
    type_to_gids = map_gids_by_signature(nest)
    _log("  - Calling _apply_param_overrides...")
    _apply_param_overrides(nest, type_to_gids, params)
    _log(f"  - Calling nest.Simulate({duration_ms})...")
    nest.Simulate(duration_ms)
    return compute_firing_rates(nest, type_to_gids)

def load_best_params():
    p = Path(BEST_PARAMS_FILE)
    if p.exists():
        with open(p, "r") as f: return json.load(f)
    return None

def format_rates(rates): return f"DN_E={rates.get('dn_excitatory_glutamatergic', 0):.1f}Hz, DN_I={rates.get('dn_inhibitory_gabaergic', 0):.1f}Hz, PC={rates.get('purkinje_cell', 0):.1f}Hz, IO={rates.get('io', 0):.1f}Hz"

def main():
    _log("auto_tune robust mode active.")

if __name__ == "__main__":
    main()
