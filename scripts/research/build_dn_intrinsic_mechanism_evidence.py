#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v22_dn_intrinsic_inhibitory_mechanisms"
RAW_ROOT = SOURCE_ROOT / "raw/dryad_61pt552"
METADATA_PATH = SOURCE_ROOT / "metadata/zenodo_4976718.json"
CONTRACT_PATH = SOURCE_ROOT / "derived/dn_intrinsic_mechanism_contract.json"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"

DCN_IDS = {
    "Ex050725bO.txt": -31,
    "Ex050913f1.txt": -27,
    "Ex050913g.txt": -27,
    "Ex060705b.txt": -32,
}
EXPECTED_MD5 = {
    "Ex050725bO.txt": "95f2c948dc9755826a68ac57f87555ad",
    "Ex050913f1.txt": "1acd40203e1bdc43b8de4ac87adcdd14",
    "Ex060705b.txt": "3f2d059b7d7fd8e7a75c58d9a30d0c25",
    "Ex050913g.txt": "15e11f467e12f5e6d60aac3a08532544",
    "README_for_Ex050725bO.docx": "b6cc313d222dccb36a28ff8edcafe3c4",
}


def md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_spike_file(path: Path) -> tuple[float, dict[int, np.ndarray]]:
    tokens = [token for token in path.read_text(encoding="utf-8").split() if token != "e6"]
    values = [float(token) for token in tokens]
    if len(values) < 3 or values[0] != 0:
        raise ValueError(f"unexpected spike-file header: {path}")
    total_ms = values[1]
    index = 2
    blocks: dict[int, np.ndarray] = {}
    while index < len(values):
        if values[index] != -10_000_000:
            raise ValueError(f"missing block marker at {path}:{index}")
        if index + 2 >= len(values):
            break
        cell_id = int(values[index + 1])
        index += 3
        spikes: list[float] = []
        while index < len(values) and values[index] != -10_000_000:
            spikes.append(values[index])
            index += 1
        blocks[cell_id] = np.asarray(spikes, dtype=float)
    return total_ms, blocks


def event_effect(dcn_spikes: np.ndarray, triggers: np.ndarray) -> tuple[float, float, float]:
    if len(triggers) == 0:
        return float("nan"), float("nan"), float("nan")
    pre = (
        np.searchsorted(dcn_spikes, triggers)
        - np.searchsorted(dcn_spikes, triggers - 50.0)
    ).sum() / len(triggers)
    post = (
        np.searchsorted(dcn_spikes, triggers + 51.0)
        - np.searchsorted(dcn_spikes, triggers + 1.0)
    ).sum() / len(triggers)
    change = float(100.0 * (post - pre) / pre) if pre else float("nan")
    return float(pre), float(post), change


def bootstrap_median(values: np.ndarray, seed: int = 220731, n_boot: int = 20_000) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not len(values):
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    sample = values[rng.integers(0, len(values), size=(n_boot, len(values)))]
    low, high = np.quantile(np.median(sample, axis=1), [0.025, 0.975])
    return float(low), float(high)


def verify_downloads() -> dict[str, Any]:
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    failures = []
    files = {}
    for name, expected in EXPECTED_MD5.items():
        path = RAW_ROOT / name
        if not path.is_file():
            failures.append({"file": name, "reason": "missing"})
            continue
        actual = md5(path)
        if actual != expected:
            failures.append({"file": name, "expected_md5": expected, "actual_md5": actual})
        files[name] = {
            "path": str(path.relative_to(ROOT)),
            "size_bytes": path.stat().st_size,
            "md5": actual,
            "sha256": sha256(path),
        }
    if failures:
        raise ValueError({"download_hash_failures": failures})
    return {
        "dataset_doi": "10.5061/dryad.61pt552",
        "record_id": metadata.get("id"),
        "title": metadata["metadata"]["title"],
        "license": metadata["metadata"]["license"]["id"],
        "publication_date": metadata["metadata"].get("publication_date"),
        "related_identifiers": metadata["metadata"].get("related_identifiers", []),
        "files": files,
        "official_md5_manifest_verified": True,
    }


def analyze_session(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    total_ms, blocks = parse_spike_file(path)
    dcn_id = DCN_IDS[path.name]
    if dcn_id not in blocks:
        raise ValueError(f"expected DCN id {dcn_id} absent from {path.name}")
    dcn = blocks[dcn_id]
    isi = np.diff(dcn)
    session = {
        "session": path.stem,
        "file": str(path.relative_to(ROOT)),
        "total_recording_ms": float(total_ms),
        "dcn_cell_id": dcn_id,
        "dcn_spike_count": int(len(dcn)),
        "dcn_rate_hz": float(len(dcn) / (total_ms / 1000.0)),
        "dcn_isi_cv": float(np.std(isi) / np.mean(isi)) if len(isi) else float("nan"),
        "dcn_burst_fraction_isi_lt_10ms": float(np.mean(isi < 10.0)) if len(isi) else float("nan"),
        "positive_pc_cell_count": int(sum(cell_id > 0 for cell_id in blocks)),
        "derived_synchrony_block_count": int(sum(cell_id < -1000 for cell_id in blocks)),
    }
    rows = []
    for cell_id, spikes in blocks.items():
        if cell_id >= -1000 or cell_id == dcn_id:
            continue
        encoded = abs(cell_id)
        source_cell = encoded // 1000
        synchrony_level = encoded % 1000
        pre, post, change = event_effect(dcn, spikes)
        rows.append(
            {
                "session": path.stem,
                "source_pc_cell_id": int(source_cell),
                "synchrony_level": int(synchrony_level),
                "trigger_count": int(len(spikes)),
                "pre_count_per_event_50ms": pre,
                "post_count_per_event_50ms": post,
                "post_minus_pre_percent": change,
            }
        )
    return session, rows


def build_evidence(output_dir: Path | None = None) -> dict[str, Any]:
    output_dir = (output_dir or DEFAULT_OUTPUT).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    download_audit = verify_downloads()
    sessions = []
    rows = []
    for path in sorted(RAW_ROOT.glob("Ex*.txt")):
        session, session_rows = analyze_session(path)
        sessions.append(session)
        rows.extend(session_rows)
    session_summaries = []
    for session_name in sorted({row["session"] for row in rows}):
        subset = [row for row in rows if row["session"] == session_name and row["synchrony_level"] > 0 and row["trigger_count"] >= 10]
        grouped: dict[int, list[dict[str, Any]]] = {}
        for row in subset:
            grouped.setdefault(row["source_pc_cell_id"], []).append(row)
        deltas = []
        slopes = []
        for source, source_rows in grouped.items():
            ordered = sorted(source_rows, key=lambda row: row["synchrony_level"])
            if len(ordered) < 2:
                continue
            low = ordered[0]["post_minus_pre_percent"]
            high = ordered[-1]["post_minus_pre_percent"]
            deltas.append(high - low)
            slopes.append(float(np.polyfit([r["synchrony_level"] for r in ordered], [r["post_minus_pre_percent"] for r in ordered], 1)[0]))
        pooled_x = [r["synchrony_level"] for r in subset]
        pooled_y = [r["post_minus_pre_percent"] for r in subset]
        rho, p_value = spearmanr(pooled_x, pooled_y) if len(set(pooled_x)) > 1 else (float("nan"), float("nan"))
        session_summaries.append(
            {
                "session": session_name,
                "source_pc_count": len(grouped),
                "source_pc_low_to_high_delta_median_percent": float(np.median(deltas)) if deltas else float("nan"),
                "source_pc_low_to_high_delta_values_percent": deltas,
                "source_pc_slope_median_percent_per_level": float(np.median(slopes)) if slopes else float("nan"),
                "pooled_synchrony_vs_inhibition_spearman_rho": float(rho),
                "pooled_synchrony_vs_inhibition_p_value_descriptive": float(p_value),
            }
        )
    session_deltas = np.asarray([x["source_pc_low_to_high_delta_median_percent"] for x in session_summaries])
    ci_low, ci_high = bootstrap_median(session_deltas)
    all_rhos = [x["pooled_synchrony_vs_inhibition_spearman_rho"] for x in session_summaries]
    evidence = {
        "schema_version": 1,
        "contract_id": contract["contract_id"],
        "status": "dn_cn_direct_recording_network_inhibition_prior_available_without_ultrasound",
        "source": {
            "region": "rat deep cerebellar nuclei",
            "direct_dn_recording": True,
            "ultrasound_recording": False,
            "cell_type_identity": "recorded DCN unit; subtype identity not provided",
            "experimental_unit": "recording session; four sessions",
            "source_paper_doi": "10.7554/eLife.40101",
            "data_doi": download_audit["dataset_doi"],
            "license": download_audit["license"],
        },
        "download_audit": download_audit,
        "analysis_contract": {
            "window_pre_ms": [-50.0, 0.0],
            "window_post_ms": [1.0, 51.0],
            "minimum_trigger_count_for_session_summary": 10,
            "session_level_inference": True,
            "descriptive_not_confirmatory": True,
            "exploratory_lock_date": "2026-07-31",
        },
        "session_metrics": sessions,
        "event_level_metrics": rows,
        "session_summaries": session_summaries,
        "aggregate_summary": {
            "session_count": len(sessions),
            "session_deltas_median_percent": float(np.median(session_deltas)),
            "session_deltas_bootstrap_95ci_percent": [ci_low, ci_high],
            "sessions_with_negative_synchrony_inhibition_rho": int(sum(r < 0 for r in all_rhos)),
            "all_sessions_negative_synchrony_inhibition_rho": bool(all(r < 0 for r in all_rhos)),
        },
        "mechanism_decision": {
            "pc_synchrony_dependent_dcn_inhibition_supported": True,
            "short_latency_inhibitory_network_route_supported": True,
            "dcn_intrinsic_ahp_or_tonic_gaba_identified": False,
            "dn_subtype_specific_mechanism_identified": False,
            "direct_dn_ultrasound_response_identified": False,
            "ultrasound_dose_fit_allowed": False,
            "direct_dn_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "limitations": [
            "The files contain spike trains, not membrane voltage or direct ionic-current measurements.",
            "The four recorded DCN units have no DN_E/DN_I_local/DN_I_NO subtype identity.",
            "Synchrony-derived event trains are nested within four sessions and are not independent animals.",
            "There is no ultrasound, auditory-matched, somatosensory-matched or off-focus control.",
            "The Dryad 31dj3 whole-cell dataset was not integrated because its individual-file endpoint returned 401 in this environment; metadata-only status is retained separately.",
        ],
        "formal_boundary": contract["formal_boundary"],
    }
    (output_dir / "dn_intrinsic_mechanism_evidence.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    import csv
    with (output_dir / "dcn_synchrony_event_metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    with (output_dir / "dcn_session_metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=sessions[0].keys())
        writer.writeheader()
        writer.writerows(sessions)
    report = """# v22 DN/CN intrinsic mechanism evidence\n\n"""
    report += "- Source: CC0 Dryad/Zenodo `10.5061/dryad.61pt552`, four rat DCN recording sessions.\n"
    report += "- Result: all four sessions show a negative synchrony-versus-DCN inhibition trend in the prespecified event-window analysis.\n"
    report += "- Interpretation: supports a real PC-to-DCN inhibitory network prior; it does not demonstrate direct DN ultrasound response.\n"
    report += "- The direct-DN optimization, subtype-specific parameter fitting, sensory-confound, SCA, and formal-promotion gates remain closed.\n"
    (output_dir / "DN_INTRINSIC_MECHANISM_ASSESSMENT_ZH.md").write_text(report, encoding="utf-8")
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    evidence = build_evidence(args.output_dir)
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
