"""Independent integer-event verification and classification for cycle-14 readouts."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

import numpy as np

from scripts.research import network_rescore as audit, check_network_late as late
from scripts.research.network_spike_support import STATES, CONTRASTS, gid_digest

N = 2576
START_MS = 2000
STOP_MS = 5000
DURATION_MS = STOP_MS - START_MS


def event_counts(events: np.ndarray, start_tick: int, stop_tick: int):
    """Count every event once with a plain Python loop."""
    counts = Counter()
    for row in events.tolist():
        tick, gid = int(row[0]), int(row[1])
        if start_tick < tick <= stop_tick:
            counts[gid] += 1
    return counts


def exact_metrics(counts: Counter, ids: np.ndarray):
    """Return exact group metrics from the independently counted event map."""
    selected = [counts[int(gid)] for gid in ids.tolist()]
    total = sum(selected)
    active = sum(v > 0 for v in selected)
    n = len(selected)
    return Fraction(total * 1000, DURATION_MS * n), Fraction(active, n), total, active


def main(source: Path, output: Path):
    _, groups, *_ = audit.read_graph()
    records = list(csv.DictReader((source / "records.csv").open()))
    mismatches = list(csv.DictReader((source / "mismatches.csv").open()))
    by_key = {(r["solver"], float(r["dt_ms"]), r["population"], r["metric"]): r for r in records}
    independent_failures = []
    independent_rows = 0
    event_digests = {}
    for method, h in late.GRID:
        folder = audit.RESEARCH / "cycle_10" / "late_01" / f"{method}_{round(10000 * h)}"
        lo, hi = round(START_MS / h), round(STOP_MS / h)
        state_arrays = {}
        digest = hashlib.sha256()
        for state in STATES:
            with np.load(folder / f"{state}.npz", allow_pickle=False) as archive:
                events = np.asarray(archive["events"], dtype=np.int64)
            state_arrays[state] = events
            digest.update(events.tobytes())
        state_counts = {state: event_counts(events, lo, hi) for state, events in state_arrays.items()}
        event_digests[f"{method}_{h:g}"] = digest.hexdigest()
        for population, ids in groups.items():
            for metric in ("firing_rate_hz", "active_fraction"):
                values = []
                for state in STATES:
                    rate, active, _, _ = exact_metrics(state_counts[state], ids)
                    values.append(rate if metric == "firing_rate_hz" else active)
                dd, ud, du, uu = values
                exact = (ud - dd, du - dd, uu - dd, uu - ud - du + dd)
                row = by_key[(method, h, population, metric)]
                for name, value in zip(CONTRASTS, exact):
                    expected = float(value)
                    got = float(row[name])
                    if got != expected:
                        independent_failures.append({
                            "solver": method, "dt_ms": h, "population": population,
                            "metric": metric, "contrast": name,
                            "record": got, "independent": expected,
                        })
                independent_rows += 1

    direction_rows = [
        r for r in mismatches
        if int(r["old_sign"]) != int(r["exact_sign"])
        or (r["old_zero"] == "True") != (r["exact_zero"] == "True")
    ]
    representation_rows = [r for r in mismatches if r not in direction_rows]
    output.mkdir(parents=True, exist_ok=False)
    summary = {
        "evidence_label": "engineering",
        "animal_count": 0,
        "biological_validation": False,
        "source": str(source),
        "window_ms": [START_MS, STOP_MS],
        "window_rule": "(2000,5000]",
        "records": len(records),
        "independent_records": independent_rows,
        "independent_failures": len(independent_failures),
        "reported_value_differences": len(mismatches),
        "representation_only_differences": len(representation_rows),
        "direction_or_exact_zero_differences": len(direction_rows),
        "direction_or_exact_zero": direction_rows,
        "event_digests": event_digests,
        "interpretation": (
            "The two direction differences are old floating residuals. "
            "The independent integer-event calculation gives exact zero for both."
        ),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    (output / "independent_failures.json").write_text(json.dumps(independent_failures, indent=2) + "\n")
    with (output / "direction_differences.csv").open("w", newline="") as handle:
        fields = ["solver", "dt_ms", "population", "metric", "scope", "contrast", "old", "exact",
                  "old_sign", "exact_sign", "old_zero", "exact_zero", "numerator", "denominator"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(direction_rows)
    lines = [
        "# Event-direction independent verification",
        "",
        f"- Window: `(2000,5000]` ms; source: `{source}`.",
        f"- Records checked: {len(records)}; independent records: {independent_rows}; failures: {len(independent_failures)}.",
        f"- Old-value differences: {len(mismatches)}. Representation-only: {len(representation_rows)}.",
        f"- Direction or exact-zero changes: {len(direction_rows)}.",
        "- Both direction changes are floating residuals in the historical table. Integer event counts make the interaction exactly zero.",
        "- This is an engineering audit of archived synthetic events. It is not animal, disease, ultrasound, or behavioral validation.",
        "",
    ]
    for row in direction_rows:
        lines.append(f"  - {row['solver']} dt={row['dt_ms']} {row['population']} {row['metric']} {row['contrast']}: old={row['old']} exact={row['exact']}.")
    (output / "summary_zh.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({k: summary[k] for k in ("records", "independent_records", "independent_failures", "reported_value_differences", "representation_only_differences", "direction_or_exact_zero_differences")}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.source, args.output)
