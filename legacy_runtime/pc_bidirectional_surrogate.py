from __future__ import annotations

import csv
import math
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_PYSONIC_SENSITIVITY_CSV = PROJECT_ROOT / "PySONIC" / "sensitivity_sonic_results.csv"


@dataclass(frozen=True)
class PCBidirectionalResponse:
    response_model: str
    response_window: str
    polarity: str
    current_amplitude_pA: float
    evaluated_pressure_kpa: float
    prf_hz: float
    duty_cycle: float
    sonication_duration_ms: float
    pysonic_reference: str
    evidence_class: str
    threshold_rule: str
    phase_locking_expected: bool
    post_stim_adaptation_expected: bool
    lookup_extrapolation_used: bool
    interpretation: str


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
    except Exception:
        return float(default)
    if not math.isfinite(out):
        return float(default)
    return out


def _linear_interp(xs: list[float], ys: list[float], x: float) -> float:
    if not xs or not ys or len(xs) != len(ys):
        raise ValueError("Interpolation requires non-empty xs/ys of equal length.")
    pairs = sorted(zip(xs, ys), key=lambda item: item[0])
    if x <= pairs[0][0]:
        return float(pairs[0][1])
    if x >= pairs[-1][0]:
        return float(pairs[-1][1])
    for (x0, y0), (x1, y1) in zip(pairs[:-1], pairs[1:]):
        if x0 <= x <= x1:
            if x1 == x0:
                return float(y0)
            alpha = (x - x0) / (x1 - x0)
            return float(y0 + alpha * (y1 - y0))
    return float(pairs[-1][1])


def load_pysonic_pc_recruitment_table(
    path: str | Path = DEFAULT_PYSONIC_SENSITIVITY_CSV,
    *,
    neuron_name: str = "PurkinjeNew",
) -> dict[float, list[tuple[float, float]]]:
    """Load local PySONIC Purkinje pressure/duty recruitment rows."""
    table: dict[float, list[tuple[float, float]]] = {}
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing PySONIC sensitivity CSV: {csv_path}")
    with csv_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if str(row.get("Neuron", "")).strip() != neuron_name:
                continue
            pressure = _as_float(row.get("Pressure_kPa"), float("nan"))
            duty = _as_float(row.get("DutyCycle"), float("nan"))
            firing = _as_float(row.get("FiringRate_Hz"), float("nan"))
            if math.isfinite(pressure) and math.isfinite(duty) and math.isfinite(firing):
                table.setdefault(float(pressure), []).append((float(duty), float(firing)))
    if not table:
        raise ValueError(f"No recruitment rows found for neuron={neuron_name!r} in {csv_path}")
    return table


def interpolate_pc_recruitment_hz(
    recruitment_table: dict[float, list[tuple[float, float]]],
    *,
    pressure_kpa: float,
    duty_cycle: float,
    forbid_pressure_extrapolation: bool = True,
) -> tuple[float, bool]:
    """Interpolate Purkinje recruitment over pressure and duty.

    Returns (firing_rate_hz, extrapolation_used). Duty is clamped to table range
    because local PySONIC rows only define sparse duty samples; pressure can be
    guarded to prevent low-pressure linear overclaim.
    """
    pressure = float(pressure_kpa)
    duty = float(duty_cycle)
    pressures = sorted(float(p) for p in recruitment_table)
    if forbid_pressure_extrapolation and (pressure < pressures[0] or pressure > pressures[-1]):
        raise ValueError(
            f"pressure_kpa={pressure:.3f} outside PC PySONIC table range "
            f"{pressures[0]:.3f}-{pressures[-1]:.3f} kPa"
        )
    extrapolation = pressure < pressures[0] or pressure > pressures[-1]

    by_pressure: dict[float, float] = {}
    for p in pressures:
        samples = recruitment_table[p]
        duties = [item[0] for item in samples]
        rates = [item[1] for item in samples]
        by_pressure[p] = _linear_interp(duties, rates, duty)

    rate = _linear_interp(pressures, [by_pressure[p] for p in pressures], pressure)
    return float(max(0.0, rate)), bool(extrapolation)


def build_default_pc_bidirectional_table(
    *,
    facilitatory_gain_pA_per_hz: float = 4.0,
    suppressive_gain_pA_per_hz: float = 2.0,
    max_facilitatory_current_pA: float = 900.0,
    max_suppressive_current_pA: float = -450.0,
) -> dict[str, Any]:
    """Return a compact, auditable PC response rule table.

    This is an exploratory surrogate table. It uses local PySONIC Purkinje
    recruitment for facilitatory amplitude and literature-bounded heuristic
    windows for entrainment/adaptive suppression. It is not a real-time
    sonophore solver and does not enable DN direct ultrasound gain.
    """
    return {
        "response_model": "pc_bidirectional_surrogate_v2",
        "pysonic_reference": "PurkinjeNew",
        "table_role": "exploratory_pc_parameter_response_generator",
        "forbid_pressure_extrapolation": True,
        "facilitatory_window": {
            "min_pressure_kpa": 50.0,
            "max_pressure_kpa": 500.0,
            "min_duty_cycle": 0.20,
            "max_duty_cycle": 0.65,
            "min_prf_hz": 300.0,
            "max_prf_hz": 1000.0,
            "gain_pA_per_hz": float(facilitatory_gain_pA_per_hz),
            "max_current_pA": float(max_facilitatory_current_pA),
            "evidence_class": "PySONIC PurkinjeNew recruitment plus PC activation literature",
        },
        "entrainment_window": {
            "min_pressure_kpa": 50.0,
            "max_pressure_kpa": 500.0,
            "min_duty_cycle": 0.03,
            "max_duty_cycle": 0.20,
            "min_prf_hz": 50.0,
            "max_prf_hz": 700.0,
            "current_fraction_of_facilitatory": 0.35,
            "evidence_class": "PC simple-spike entrainment literature; mean-rate change not required",
        },
        "suppressive_candidate_window": {
            "min_pressure_kpa": 50.0,
            "max_pressure_kpa": 500.0,
            "min_duty_cycle": 0.70,
            "max_duty_cycle": 1.00,
            "min_prf_hz": 700.0,
            "max_prf_hz": 2000.0,
            "min_sonication_duration_ms": 250.0,
            "gain_pA_per_hz": float(suppressive_gain_pA_per_hz),
            "max_current_pA": float(max_suppressive_current_pA),
            "evidence_class": (
                "hypothesis: high energy/adaptation window; requires PC-specific "
                "firing/calcium validation before mechanistic claim"
            ),
        },
    }


def _in_range(value: float, lower: float, upper: float) -> bool:
    return float(lower) <= float(value) <= float(upper)


def classify_pc_bidirectional_window(
    *,
    pressure_kpa: float,
    prf_hz: float,
    duty_cycle: float,
    sonication_duration_ms: float,
    table: dict[str, Any] | None = None,
) -> str:
    rules = table or build_default_pc_bidirectional_table()
    pressure = float(pressure_kpa)
    prf = float(prf_hz)
    duty = float(duty_cycle)
    duration = float(sonication_duration_ms)

    suppressive = rules["suppressive_candidate_window"]
    if (
        _in_range(pressure, suppressive["min_pressure_kpa"], suppressive["max_pressure_kpa"])
        and _in_range(duty, suppressive["min_duty_cycle"], suppressive["max_duty_cycle"])
        and _in_range(prf, suppressive["min_prf_hz"], suppressive["max_prf_hz"])
        and duration >= float(suppressive["min_sonication_duration_ms"])
    ):
        return "suppressive_candidate"

    entrainment = rules["entrainment_window"]
    if (
        _in_range(pressure, entrainment["min_pressure_kpa"], entrainment["max_pressure_kpa"])
        and _in_range(duty, entrainment["min_duty_cycle"], entrainment["max_duty_cycle"])
        and _in_range(prf, entrainment["min_prf_hz"], entrainment["max_prf_hz"])
    ):
        return "entrainment"

    facilitatory = rules["facilitatory_window"]
    if (
        _in_range(pressure, facilitatory["min_pressure_kpa"], facilitatory["max_pressure_kpa"])
        and _in_range(duty, facilitatory["min_duty_cycle"], facilitatory["max_duty_cycle"])
        and _in_range(prf, facilitatory["min_prf_hz"], facilitatory["max_prf_hz"])
    ):
        return "facilitatory"

    return "subthreshold_or_unsupported"


def evaluate_pc_bidirectional_response(
    *,
    pressure_kpa: float,
    prf_hz: float,
    duty_cycle: float,
    sonication_duration_ms: float,
    recruitment_table: dict[float, list[tuple[float, float]]] | None = None,
    response_table: dict[str, Any] | None = None,
) -> PCBidirectionalResponse:
    rules = response_table or build_default_pc_bidirectional_table()
    recruitment = recruitment_table or load_pysonic_pc_recruitment_table()
    window = classify_pc_bidirectional_window(
        pressure_kpa=pressure_kpa,
        prf_hz=prf_hz,
        duty_cycle=duty_cycle,
        sonication_duration_ms=sonication_duration_ms,
        table=rules,
    )
    forbid_extrapolation = bool(rules.get("forbid_pressure_extrapolation", True))
    recruitment_hz, extrapolated = interpolate_pc_recruitment_hz(
        recruitment,
        pressure_kpa=pressure_kpa,
        duty_cycle=duty_cycle,
        forbid_pressure_extrapolation=forbid_extrapolation,
    )

    if window == "facilitatory":
        rule = rules["facilitatory_window"]
        current = min(
            float(rule["max_current_pA"]),
            max(0.0, recruitment_hz * float(rule["gain_pA_per_hz"])),
        )
        return PCBidirectionalResponse(
            response_model=str(rules["response_model"]),
            response_window=window,
            polarity="depolarizing",
            current_amplitude_pA=float(current),
            evaluated_pressure_kpa=float(pressure_kpa),
            prf_hz=float(prf_hz),
            duty_cycle=float(duty_cycle),
            sonication_duration_ms=float(sonication_duration_ms),
            pysonic_reference=str(rules["pysonic_reference"]),
            evidence_class=str(rule["evidence_class"]),
            threshold_rule="PySONIC PurkinjeNew firing-rate recruitment, no pressure extrapolation",
            phase_locking_expected=False,
            post_stim_adaptation_expected=False,
            lookup_extrapolation_used=extrapolated,
            interpretation="PC facilitatory ultrasound surrogate; DN changes remain network-mediated",
        )

    if window == "entrainment":
        rule = rules["entrainment_window"]
        fac_rule = rules["facilitatory_window"]
        fraction = float(rule["current_fraction_of_facilitatory"])
        current = min(
            float(fac_rule["max_current_pA"]) * fraction,
            max(0.0, recruitment_hz * float(fac_rule["gain_pA_per_hz"]) * fraction),
        )
        return PCBidirectionalResponse(
            response_model=str(rules["response_model"]),
            response_window=window,
            polarity="phase_locked_depolarizing",
            current_amplitude_pA=float(current),
            evaluated_pressure_kpa=float(pressure_kpa),
            prf_hz=float(prf_hz),
            duty_cycle=float(duty_cycle),
            sonication_duration_ms=float(sonication_duration_ms),
            pysonic_reference=str(rules["pysonic_reference"]),
            evidence_class=str(rule["evidence_class"]),
            threshold_rule="low-duty PC entrainment window; mean-rate recovery is not assumed",
            phase_locking_expected=True,
            post_stim_adaptation_expected=False,
            lookup_extrapolation_used=extrapolated,
            interpretation="PC entrainment surrogate; evaluate timing/phase locking, not only mean rate",
        )

    if window == "suppressive_candidate":
        rule = rules["suppressive_candidate_window"]
        current = -min(
            abs(float(rule["max_current_pA"])),
            max(0.0, recruitment_hz * float(rule["gain_pA_per_hz"])),
        )
        return PCBidirectionalResponse(
            response_model=str(rules["response_model"]),
            response_window=window,
            polarity="hyperpolarizing_candidate",
            current_amplitude_pA=float(current),
            evaluated_pressure_kpa=float(pressure_kpa),
            prf_hz=float(prf_hz),
            duty_cycle=float(duty_cycle),
            sonication_duration_ms=float(sonication_duration_ms),
            pysonic_reference=str(rules["pysonic_reference"]),
            evidence_class=str(rule["evidence_class"]),
            threshold_rule="high-duty/high-PRF adaptation candidate; exploratory only",
            phase_locking_expected=False,
            post_stim_adaptation_expected=True,
            lookup_extrapolation_used=extrapolated,
            interpretation=(
                "PC suppressive candidate surrogate; requires validation before "
                "claiming PC-specific inhibitory ultrasound mechanism"
            ),
        )

    return PCBidirectionalResponse(
        response_model=str(rules["response_model"]),
        response_window=window,
        polarity="none",
        current_amplitude_pA=0.0,
        evaluated_pressure_kpa=float(pressure_kpa),
        prf_hz=float(prf_hz),
        duty_cycle=float(duty_cycle),
        sonication_duration_ms=float(sonication_duration_ms),
        pysonic_reference=str(rules["pysonic_reference"]),
        evidence_class="outside supported PC parameter-response windows",
        threshold_rule="no surrogate current outside supported/exploratory windows",
        phase_locking_expected=False,
        post_stim_adaptation_expected=False,
        lookup_extrapolation_used=extrapolated,
        interpretation="No PC direct surrogate current for unsupported parameter window",
    )


def response_to_metadata(response: PCBidirectionalResponse) -> dict[str, Any]:
    return asdict(response)
