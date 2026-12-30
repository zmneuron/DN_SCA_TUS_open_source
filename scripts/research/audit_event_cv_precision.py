"""Independent exact-event audit of ISI CV and CV2 in the frozen late archive.

This script reads archived integer tick/GID events only.  It does not import the
simulation backend and does not launch a network run.  CV2 is reduced as exact
rationals.  ISI CV is checked from an exact rational square, with a high
precision Decimal square-root for the aggregate comparison.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from decimal import Decimal, getcontext
from fractions import Fraction
from pathlib import Path

import numpy as np

from scripts.research import network_rescore as audit, check_network_late as late
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, save
from scripts.research.network_spike_support import STATES, CONTRASTS, gid_digest

getcontext().prec = 90
SOURCE = RESEARCH / "cycle_10/late_01"
WINDOW_MS = (2000, 5000)
N = 2576


def decimal_fraction(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def train_values(events: np.ndarray, gids: np.ndarray, dt: float):
    """Return integer gaps for each requested GID in the fixed window."""
    start = round(WINDOW_MS[0] / dt)
    stop = round(WINDOW_MS[1] / dt)
    trains = {int(gid): [] for gid in gids.tolist()}
    for tick, gid in events.tolist():
        tick, gid = int(tick), int(gid)
        if start < tick <= stop and gid in trains:
            trains[gid].append(tick)
    return trains


def cell_metrics(ticks: list[int]):
    if len(ticks) < 3:
        return None, None
    gaps = [b - a for a, b in zip(ticks, ticks[1:])]
    k = len(gaps)
    span = sum(gaps)
    cv_square = Fraction(k * (k * sum(x * x for x in gaps) - span * span),
                         (k - 1) * span * span)
    cv2 = sum((Fraction(2 * abs(a - b), a + b)
               for a, b in zip(gaps, gaps[1:])), Fraction(0, 1)) / (k - 1)
    return cv_square, cv2


def aggregate(trains: dict[int, list[int]], ids: np.ndarray, metric: str):
    values = {}
    for gid in ids.tolist():
        cv_square, cv2 = cell_metrics(trains[int(gid)])
        value = cv2 if metric == "cv2" else cv_square
        if value is not None:
            values[int(gid)] = value
    if not values:
        return None, set()
    if metric == "cv2":
        return sum(values.values(), Fraction(0, 1)) / len(values), set(values)
    # Store a high precision Decimal mean of sqrt(exact CV^2).  The underlying
    # per-cell square is exact even though the conventional CV contains sqrt.
    mean = sum((decimal_fraction(v).sqrt() for v in values.values()), Decimal(0)) / Decimal(len(values))
    return mean, set(values)


def old_decimal(value):
    return None if value is None else Decimal(str(float(value)))


def sign(value):
    if value is None:
        return None
    return (value > 0) - (value < 0)


def main(output: Path):
    graph, groups, *_ = audit.read_graph()
    del graph
    rows = []
    mismatches = []
    for method, dt in late.GRID:
        folder = SOURCE / f"{method}_{round(10000 * dt)}"
        exchange = json.loads(gzip.open(folder / "exchange.json.gz", "rt").read())
        state_trains = {}
        for state in STATES:
            with np.load(folder / f"{state}.npz", allow_pickle=False) as archive:
                events = np.asarray(archive["events"], dtype=np.int64)
            state_trains[state] = {name: train_values(events, ids, dt)
                                   for name, ids in groups.items()}
        for population, ids in groups.items():
            for metric in ("isi_cv", "cv2"):
                state_values = {}
                state_support = {}
                for state in STATES:
                    value, support = aggregate(state_trains[state][population], ids, metric)
                    state_values[state] = value
                    state_support[state] = support
                common = set.intersection(*(state_support[s] for s in STATES))
                common_values = {}
                for state in STATES:
                    # Re-aggregate the exact cell values on the four-way support.
                    value, support = aggregate(state_trains[state][population],
                                               np.asarray(sorted(common), dtype=np.int64), metric)
                    common_values[state] = value
                for scope, values, support in (("all", state_values, state_support),
                                               ("common", common_values, {s: common for s in STATES})):
                    old = exchange["decompositions"][population][metric][scope]
                    old_readouts = {s: old["readouts"][s] for s in STATES}
                    exact_effects = None
                    if all(values[s] is not None for s in STATES):
                        dd, ud, du, uu = (values[s] for s in STATES)
                        exact_effects = (ud - dd, du - dd, uu - dd, uu - ud - du + dd)
                    old_effects = tuple(old[name] for name in CONTRASTS)
                    exact_effects_float = tuple(None if exact_effects is None else
                                                (float(v) if isinstance(v, Fraction) else float(v))
                                                for v in (exact_effects or (None,) * 4))
                    for state in STATES:
                        exact = values[state]
                        exact_decimal = None if exact is None else (
                            decimal_fraction(exact) if metric == "cv2" else exact
                        )
                        old_value = old_decimal(old_readouts[state])
                        diff = None if exact_decimal is None else abs(old_value - exact_decimal)
                        rows.append(dict(method=method, dt_ms=dt, population=population,
                                         metric=metric, scope=scope, state=state,
                                         n_exact=len(support[state]), old=old_readouts[state],
                                         exact=float(exact_decimal) if exact_decimal is not None else None,
                                         abs_diff=float(diff) if diff is not None else None))
                    for name, old_value, exact in zip(CONTRASTS, old_effects, exact_effects or (None,) * 4):
                        exact_decimal = None if exact is None else (decimal_fraction(exact)
                                                                      if metric == "cv2" else exact)
                        old_dec = old_decimal(old_value)
                        diff = None if exact_decimal is None else abs(old_dec - exact_decimal)
                        old_sign, exact_sign = sign(old_dec), sign(exact_decimal)
                        changed = old_sign != exact_sign or ((old_dec == 0) != (exact_decimal == 0)
                                                             if exact_decimal is not None else False)
                        if diff is not None and (changed or diff > Decimal("1e-12")):
                            mismatches.append(dict(method=method, dt_ms=dt, population=population,
                                                   metric=metric, scope=scope, contrast=name,
                                                   old=float(old_dec), exact=float(exact_decimal),
                                                   abs_diff=float(diff), old_sign=old_sign,
                                                   exact_sign=exact_sign, old_zero=old_dec == 0,
                                                   exact_zero=exact_decimal == 0))
                    rows.append(dict(method=method, dt_ms=dt, population=population,
                                     metric=metric, scope=scope, state="__effects__",
                                     n_exact=min(len(v) for v in support.values()),
                                     old_effects=list(old_effects), exact_effects=list(exact_effects_float)))
    with (output / "cell_and_effect_rows.csv").open("w", newline="") as handle:
        fields = sorted({key for row in rows for key in row})
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    with (output / "mismatches.csv").open("w", newline="") as handle:
        fields = sorted({key for row in mismatches for key in row}) if mismatches else ["method"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(mismatches)
    summary = dict(evidence_label="engineering", animal_count=0, biological_validation=False,
                   source=str(SOURCE), window_ms=list(WINDOW_MS), settings=len(late.GRID),
                   rows=len(rows), mismatches=len(mismatches),
                   direction_changes=sum(bool(r["old_sign"] != r["exact_sign"] or r["old_zero"] != r["exact_zero"])
                                        for r in mismatches),
                   metrics=["isi_cv", "cv2"],
                   interpretation="Exact integer-event audit only. No animal, disease, ultrasound, or behavior inference.")
    save(output / "summary.json", summary)
    (output / "summary_zh.md").write_text(
        "# 事件级 CV/CV2 精度独立复核\n\n"
        f"- 来源：`{SOURCE}`，窗口：`({WINDOW_MS[0]},{WINDOW_MS[1]}]` ms。\n"
        f"- 复核设置：{len(late.GRID)}，记录行：{len(rows)}，超过 1e-12 或方向/零状态变化：{len(mismatches)}。\n"
        "- CV2 使用整数间隔的 Fraction 精确求和。ISI CV 先计算精确的 CV²，再用 90 位 Decimal 平方根汇总。\n"
        "- 结果仅用于归档合成事件的工程数值边界，不是动物、疾病、超声疗效、机制或行为验证。\n")
    meta = context(__file__, SOURCE / "sha256.json")
    meta.update(source=str(SOURCE), window_ms=list(WINDOW_MS), simulations_executed=0,
                metrics=["isi_cv", "cv2"], rows=len(rows), mismatches=len(mismatches),
                exact_cv2=True, exact_cv_square=True, biological_validation=False, animal_count=0)
    save(output / "receipt.json", meta)
    index(output)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    main(fresh(parser.parse_args().output))
