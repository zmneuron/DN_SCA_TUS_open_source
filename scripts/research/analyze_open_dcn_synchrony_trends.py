#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr


ROOT = Path(__file__).resolve().parents[2]
RAW_ROOT = ROOT / "research/open_data_v5_goal/raw/zenodo-dcn-synchrony"
OUTPUT_ROOT = ROOT / "research/open_data_v5_goal/derived"
DCN_IDS = {-27, -31, -32}
SENTINEL = -10_000_000


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_session(path: Path) -> tuple[float, list[dict]]:
    values = [line.strip() for line in path.read_text(encoding="ascii").replace("\r", "\n").splitlines() if line.strip()]
    if len(values) < 4 or values[0] != "e6" or int(float(values[1])) != 0:
        raise ValueError(f"Unexpected DCN synchrony header: {path}")
    duration_ms = float(values[2])
    trains = []
    index = 3
    while index < len(values):
        if int(float(values[index])) != SENTINEL:
            raise ValueError(f"Expected sentinel at line {index + 1}: {path}")
        if index + 1 == len(values):
            break
        cell_id_1 = int(float(values[index + 1]))
        cell_id_2 = int(float(values[index + 2]))
        stop = index + 3
        while stop < len(values) and int(float(values[stop])) != SENTINEL:
            stop += 1
        spikes = np.asarray([float(value) for value in values[index + 3 : stop]], dtype=float)
        trains.append({"cell_id_1": cell_id_1, "cell_id_2": cell_id_2, "spikes_ms": spikes})
        index = stop
    return duration_ms, trains


def decode_derived_id(cell_id: int) -> tuple[int, int] | None:
    if cell_id >= -999 or cell_id in DCN_IDS:
        return None
    encoded = abs(cell_id)
    synchrony_level = encoded % 1000
    source_cell_id = encoded // 1000
    if synchrony_level < 1:
        return None
    return source_cell_id, synchrony_level


def event_metrics(dcn_spikes: np.ndarray, events: np.ndarray) -> dict[str, float]:
    events = events[(events >= 50.0) & (events <= float(dcn_spikes[-1]) - 100.0)]
    if events.size == 0:
        return {
            "event_count": 0,
            "pre_rate_hz": float("nan"),
            "early_post_rate_hz": float("nan"),
            "late_post_rate_hz": float("nan"),
            "early_delta_hz": float("nan"),
            "late_delta_hz": float("nan"),
            "pause_probability_20ms": float("nan"),
            "median_next_spike_latency_ms": float("nan"),
        }
    pre_counts = np.zeros(events.size)
    early_counts = np.zeros(events.size)
    late_counts = np.zeros(events.size)
    latencies = np.full(events.size, np.nan)
    for index, event in enumerate(events):
        left = np.searchsorted(dcn_spikes, event - 20.0, side="left")
        center = np.searchsorted(dcn_spikes, event, side="left")
        early_stop = np.searchsorted(dcn_spikes, event + 20.0, side="left")
        late_stop = np.searchsorted(dcn_spikes, event + 50.0, side="left")
        pre_counts[index] = center - left
        early_counts[index] = early_stop - center
        late_counts[index] = late_stop - early_stop
        if center < dcn_spikes.size:
            latencies[index] = dcn_spikes[center] - event
    pre_rate = float(np.mean(pre_counts) / 0.020)
    early_rate = float(np.mean(early_counts) / 0.020)
    late_rate = float(np.mean(late_counts) / 0.030)
    return {
        "event_count": int(events.size),
        "pre_rate_hz": pre_rate,
        "early_post_rate_hz": early_rate,
        "late_post_rate_hz": late_rate,
        "early_delta_hz": early_rate - pre_rate,
        "late_delta_hz": late_rate - pre_rate,
        "pause_probability_20ms": float(np.mean(early_counts == 0)),
        "median_next_spike_latency_ms": float(np.nanmedian(latencies)),
    }


def main() -> int:
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    rows = []
    session_rows = []
    source_hashes = {}
    for path in sorted(RAW_ROOT.glob("*.txt")):
        source_hashes[str(path.relative_to(ROOT))] = sha256_file(path)
        duration_ms, trains = parse_session(path)
        dcn_candidates = [train for train in trains if train["cell_id_1"] in DCN_IDS]
        if len(dcn_candidates) != 1:
            raise ValueError(f"Expected exactly one DCN train in {path}, observed {len(dcn_candidates)}")
        dcn = dcn_candidates[0]["spikes_ms"]
        baseline_rate = float(dcn.size / (duration_ms / 1000.0))
        session_rows.append(
            {
                "session_id": path.stem,
                "duration_ms": duration_ms,
                "dcn_cell_id": dcn_candidates[0]["cell_id_1"],
                "dcn_spike_count": int(dcn.size),
                "dcn_baseline_rate_hz": baseline_rate,
                "purkinje_train_count": sum(train["cell_id_1"] > 0 for train in trains),
                "derived_event_train_count": sum(decode_derived_id(train["cell_id_1"]) is not None for train in trains),
            }
        )
        for train in trains:
            decoded = decode_derived_id(train["cell_id_1"])
            if decoded is None:
                continue
            source_cell_id, synchrony_level = decoded
            rows.append(
                {
                    "dataset_id": "zenodo-4976718-dcn-synchrony",
                    "session_id": path.stem,
                    "dcn_cell_id": dcn_candidates[0]["cell_id_1"],
                    "purkinje_source_cell_id": source_cell_id,
                    "synchrony_level": synchrony_level,
                    "dcn_baseline_rate_hz": baseline_rate,
                    **event_metrics(dcn, train["spikes_ms"]),
                }
            )
    events = pd.DataFrame(rows)
    sessions = pd.DataFrame(session_rows)
    events.to_csv(OUTPUT_ROOT / "dcn_synchrony_event_response.csv", index=False)
    sessions.to_csv(OUTPUT_ROOT / "dcn_synchrony_session_summary.csv", index=False)

    trend_rows = []
    for session_id, group in events.groupby("session_id"):
        valid = group[group["event_count"] >= 20]
        for metric in ("early_delta_hz", "late_delta_hz", "pause_probability_20ms", "median_next_spike_latency_ms"):
            correlation = spearmanr(valid["synchrony_level"], valid[metric], nan_policy="omit")
            trend_rows.append(
                {
                    "session_id": session_id,
                    "metric": metric,
                    "train_count": int(len(valid)),
                    "spearman_rho": float(correlation.statistic),
                    "p_value": float(correlation.pvalue),
                }
            )
    trends = pd.DataFrame(trend_rows)
    trends.to_csv(OUTPUT_ROOT / "dcn_synchrony_level_trends.csv", index=False)
    direction = trends.groupby("metric")["spearman_rho"].agg(["count", "median", lambda values: int(np.sum(values > 0)), lambda values: int(np.sum(values < 0))])
    direction.columns = ["session_count", "median_spearman_rho", "positive_sessions", "negative_sessions"]
    constraint = {
        "schema_version": 1,
        "status": "non_ultrasound_dn_trend_prior",
        "dataset_id": "zenodo-4976718-dcn-synchrony",
        "source_doi": "10.5281/zenodo.4976718",
        "license": "CC0-1.0",
        "session_count": int(len(sessions)),
        "dcn_baseline_rate_hz": {
            "median": float(sessions["dcn_baseline_rate_hz"].median()),
            "minimum": float(sessions["dcn_baseline_rate_hz"].min()),
            "maximum": float(sessions["dcn_baseline_rate_hz"].max()),
        },
        "trend_summary": direction.reset_index().to_dict("records"),
        "source_hashes": source_hashes,
        "allowed_use": "Constrain DN pause, inhibition and rebound trend plausibility under synchronized Purkinje complex-spike events.",
        "forbidden_use": "This dataset contains no ultrasound and cannot fit ultrasound conductance amplitudes or establish bidirectional DN ultrasound control.",
    }
    (OUTPUT_ROOT / "dcn_synchrony_trend_constraint.json").write_text(
        json.dumps(constraint, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(constraint, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
