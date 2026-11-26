from __future__ import annotations

import csv
import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median


PROJECT_ROOT = Path(__file__).resolve().parent
PYSONIC_ROOT = PROJECT_ROOT / "PySONIC"
DEFAULT_SENSITIVITY_CSV = PYSONIC_ROOT / "sensitivity_sonic_results.csv"
DEFAULT_EQUIVALENT_CURRENT_CSV = PYSONIC_ROOT / "equivalent_current_mapping.csv"
DEFAULT_REFERENCE_OUTPUT_JSON = PYSONIC_ROOT / "sonic_calibration_reference_dc030.json"

REFERENCE_CARRIER_HZ = 500_000.0
REFERENCE_SONOPHORE_RADIUS_NM = 32.0
REFERENCE_EQUIVALENT_CURRENT_DUTY = 1.0


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _coerce_float(value: object, *, context: str) -> float:
    try:
        return float(value)
    except Exception as exc:
        raise ValueError(f"Cannot parse float for {context}: {value!r}") from exc


def _linear_interp(xs: list[float], ys: list[float], x: float) -> float:
    if not xs or not ys or len(xs) != len(ys):
        raise ValueError("Interpolation requires non-empty xs/ys of equal length.")
    if len(xs) == 1:
        return float(ys[0])
    pairs = sorted(zip(xs, ys), key=lambda item: item[0])
    x_sorted = [float(item[0]) for item in pairs]
    y_sorted = [float(item[1]) for item in pairs]
    if x <= x_sorted[0]:
        return y_sorted[0]
    if x >= x_sorted[-1]:
        return y_sorted[-1]
    for i in range(len(x_sorted) - 1):
        x0, x1 = x_sorted[i], x_sorted[i + 1]
        if x0 <= x <= x1:
            y0, y1 = y_sorted[i], y_sorted[i + 1]
            if x1 == x0:
                return y0
            alpha = (x - x0) / (x1 - x0)
            return y0 + alpha * (y1 - y0)
    return y_sorted[-1]


def _through_origin_gain(x_vals: list[float], y_vals: list[float]) -> float:
    numer = sum(float(x) * float(y) for x, y in zip(x_vals, y_vals))
    denom = sum(float(x) * float(x) for x in x_vals)
    if denom <= 0.0:
        return 0.0
    return numer / denom


def _rmse(x_vals: list[float], y_vals: list[float], gain: float) -> float:
    if not x_vals:
        return 0.0
    err_sq = [(gain * float(x) - float(y)) ** 2 for x, y in zip(x_vals, y_vals)]
    return (sum(err_sq) / len(err_sq)) ** 0.5


def _microfarad_per_cm2_to_f_per_m2(value: float) -> float:
    return float(value) * 1.0e-2


def _density_to_current_pA(current_density_mA_per_m2: float, *, c_m_pF: float, cm0_f_per_m2: float) -> tuple[float, float]:
    area_m2 = (float(c_m_pF) * 1.0e-12) / float(cm0_f_per_m2)
    current_pA = float(current_density_mA_per_m2) * 1.0e-3 * area_m2 * 1.0e12
    return current_pA, area_m2


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"Required calibration table not found: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _build_recruitment_table(rows: list[dict[str, str]], neuron_name: str) -> dict[float, list[tuple[float, float]]]:
    table: dict[float, list[tuple[float, float]]] = {}
    for row in rows:
        if str(row.get("Neuron", "")).strip() != neuron_name:
            continue
        pressure = _coerce_float(row.get("Pressure_kPa", ""), context=f"{neuron_name}:Pressure_kPa")
        duty = _coerce_float(row.get("DutyCycle", ""), context=f"{neuron_name}:DutyCycle")
        firing_rate = _coerce_float(row.get("FiringRate_Hz", ""), context=f"{neuron_name}:FiringRate_Hz")
        table.setdefault(pressure, []).append((duty, firing_rate))
    if not table:
        raise ValueError(f"No recruitment rows found for neuron={neuron_name}")
    return table


def _recruitment_by_pressure(table: dict[float, list[tuple[float, float]]], target_duty: float) -> dict[float, float]:
    interpolated: dict[float, float] = {}
    for pressure, duty_samples in table.items():
        duties = [float(duty) for duty, _ in duty_samples]
        firing_rates = [float(fr) for _, fr in duty_samples]
        interpolated[pressure] = _linear_interp(duties, firing_rates, float(target_duty))
    return interpolated


@dataclass(frozen=True)
class CalibrationFamily:
    family: str
    pysonic_reference: str
    polarity: str
    gain_pA_per_kpa: float
    bias_pA: float
    c_m_pF: float
    cm0_f_per_m2: float
    equivalent_area_m2: float
    target_duty_cycle: float
    duty_scale_vs_reference: float
    last_zero_pressure_kpa: float | None
    first_positive_pressure_kpa: float | None
    response_span_hz: float
    fit_rmse_pA: float
    fit_points: list[dict[str, float]]
    calibration_note: str


CELL_FAMILY_SPECS = {
    "purkinje_cell": {
        "pysonic_reference": "PurkinjeNew",
        "c_m_pF": 334.0,
        "cm0_f_per_m2": _microfarad_per_cm2_to_f_per_m2(1.16),
        "polarity": "depolarizing",
    },
    "dn_excitatory_glutamatergic": {
        "pysonic_reference": "DCN_Proj",
        "c_m_pF": 142.0,
        "cm0_f_per_m2": _microfarad_per_cm2_to_f_per_m2(1.0),
        "polarity": "hyperpolarizing",
    },
    "dn_inhibitory_gabaergic": {
        "pysonic_reference": "DCN_Int",
        "c_m_pF": 45.0,
        "cm0_f_per_m2": _microfarad_per_cm2_to_f_per_m2(1.0),
        "polarity": "hyperpolarizing",
    },
}


def calibrate_sonic_gains(
    duty_cycle: float,
    *,
    sensitivity_csv: Path | None = None,
    equivalent_current_csv: Path | None = None,
) -> dict[str, object]:
    sensitivity_csv = Path(sensitivity_csv or DEFAULT_SENSITIVITY_CSV)
    equivalent_current_csv = Path(equivalent_current_csv or DEFAULT_EQUIVALENT_CURRENT_CSV)

    sensitivity_rows = _read_csv_rows(sensitivity_csv)
    equivalent_rows = _read_csv_rows(equivalent_current_csv)

    pc_spec = CELL_FAMILY_SPECS["purkinje_cell"]
    pc_recruitment_table = _build_recruitment_table(sensitivity_rows, pc_spec["pysonic_reference"])
    pc_target_recruitment = _recruitment_by_pressure(pc_recruitment_table, float(duty_cycle))
    pc_reference_recruitment = _recruitment_by_pressure(pc_recruitment_table, REFERENCE_EQUIVALENT_CURRENT_DUTY)

    pc_ratios: list[float] = []
    last_zero_pressure: float | None = None
    first_positive_pressure: float | None = None
    for pressure in sorted(pc_target_recruitment):
        target_fr = float(pc_target_recruitment[pressure])
        reference_fr = float(pc_reference_recruitment.get(pressure, 0.0))
        if target_fr <= 0.0:
            last_zero_pressure = pressure
        if first_positive_pressure is None and target_fr > 0.0:
            first_positive_pressure = pressure
        if target_fr > 0.0 and reference_fr > 0.0:
            pc_ratios.append(target_fr / reference_fr)

    if not pc_ratios:
        raise RuntimeError("Purkinje recruitment table did not yield a positive duty-scaling ratio.")

    pc_duty_scale = float(median(pc_ratios))
    pc_x_vals: list[float] = []
    pc_y_vals: list[float] = []
    pc_fit_points: list[dict[str, float]] = []
    _, pc_area_m2 = _density_to_current_pA(
        0.0,
        c_m_pF=pc_spec["c_m_pF"],
        cm0_f_per_m2=pc_spec["cm0_f_per_m2"],
    )
    for row in equivalent_rows:
        pressure = _coerce_float(row.get("P_ac_kPa", ""), context="equivalent_current_mapping:P_ac_kPa")
        eq_current_density_ref = _coerce_float(
            row.get("Eq_I_mA_m2", ""),
            context=f"equivalent_current_mapping:Eq_I_mA_m2@{pressure}",
        )
        eq_current_density_target = eq_current_density_ref * pc_duty_scale
        eq_current_pA, _ = _density_to_current_pA(
            eq_current_density_target,
            c_m_pF=pc_spec["c_m_pF"],
            cm0_f_per_m2=pc_spec["cm0_f_per_m2"],
        )
        pc_x_vals.append(pressure)
        pc_y_vals.append(eq_current_pA)
        pc_fit_points.append(
            {
                "pressure_kpa": pressure,
                "eq_current_density_ref_mA_per_m2": eq_current_density_ref,
                "eq_current_density_target_mA_per_m2": eq_current_density_target,
                "eq_current_pA": eq_current_pA,
            }
        )

    pc_gain = float(_through_origin_gain(pc_x_vals, pc_y_vals))
    pc_rmse = float(_rmse(pc_x_vals, pc_y_vals, pc_gain))
    pc_span = float(max(pc_target_recruitment.values()) - min(pc_target_recruitment.values()))

    families: dict[str, CalibrationFamily] = {
        "purkinje_cell": CalibrationFamily(
            family="purkinje_cell",
            pysonic_reference=pc_spec["pysonic_reference"],
            polarity=str(pc_spec["polarity"]),
            gain_pA_per_kpa=pc_gain,
            bias_pA=0.0,
            c_m_pF=float(pc_spec["c_m_pF"]),
            cm0_f_per_m2=float(pc_spec["cm0_f_per_m2"]),
            equivalent_area_m2=float(pc_area_m2),
            target_duty_cycle=float(duty_cycle),
            duty_scale_vs_reference=pc_duty_scale,
            last_zero_pressure_kpa=last_zero_pressure,
            first_positive_pressure_kpa=first_positive_pressure,
            response_span_hz=pc_span,
            fit_rmse_pA=pc_rmse,
            fit_points=pc_fit_points,
            calibration_note=(
                "Purkinje gain was obtained by duty-scaling the local PySONIC equivalent-current "
                "mapping with PurkinjeNew recruitment tables, then converting current density to "
                "whole-cell current using NEST C_m and literature Cm0. The equivalent-current table "
                "is a local electrical back-fit reference rather than a direct Purkinje current recording."
            ),
        )
    }

    for family in ("dn_excitatory_glutamatergic", "dn_inhibitory_gabaergic"):
        spec = CELL_FAMILY_SPECS[family]
        table = _build_recruitment_table(sensitivity_rows, spec["pysonic_reference"])
        target_recruitment = _recruitment_by_pressure(table, float(duty_cycle))
        span = float(max(target_recruitment.values()) - min(target_recruitment.values()))
        _, area_m2 = _density_to_current_pA(
            0.0,
            c_m_pF=spec["c_m_pF"],
            cm0_f_per_m2=spec["cm0_f_per_m2"],
        )
        families[family] = CalibrationFamily(
            family=family,
            pysonic_reference=spec["pysonic_reference"],
            polarity=str(spec["polarity"]),
            gain_pA_per_kpa=0.0,
            bias_pA=0.0,
            c_m_pF=float(spec["c_m_pF"]),
            cm0_f_per_m2=float(spec["cm0_f_per_m2"]),
            equivalent_area_m2=float(area_m2),
            target_duty_cycle=float(duty_cycle),
            duty_scale_vs_reference=1.0,
            last_zero_pressure_kpa=None,
            first_positive_pressure_kpa=None,
            response_span_hz=span,
            fit_rmse_pA=0.0,
            fit_points=[],
            calibration_note=(
                "Direct dentate surrogate gain is constrained to zero because the local PySONIC "
                "DCN_Proj/DCN_Int recruitment tables are pressure-flat across the scanned 50-500 kPa range."
            ),
        )

    calibration_source = (
        "PySONIC sensitivity_sonic_results.csv + equivalent_current_mapping.csv "
        "(duty-scaled whole-cell back-fit; local electrical reference)"
    )

    families_payload = {name: asdict(payload) for name, payload in families.items()}
    return {
        "generated_at_utc": _utc_now_iso(),
        "calibration_source": calibration_source,
        "target_duty_cycle": float(duty_cycle),
        "reference_duty_cycle_for_current_mapping": float(REFERENCE_EQUIVALENT_CURRENT_DUTY),
        "reference_carrier_hz": float(REFERENCE_CARRIER_HZ),
        "sonophore_radius_nm": float(REFERENCE_SONOPHORE_RADIUS_NM),
        "reference_files": {
            "sensitivity_sonic_results_csv": str(sensitivity_csv),
            "equivalent_current_mapping_csv": str(equivalent_current_csv),
        },
        "families": families_payload,
        "suggested_config": {
            "sonic_pc_gain_pA_per_kpa": float(families_payload["purkinje_cell"]["gain_pA_per_kpa"]),
            "sonic_dn_gain_pA_per_kpa": 0.0,
            "sonic_pc_bias_pA": 0.0,
            "sonic_dn_bias_pA": 0.0,
            "sonic_calibration_source": (
                f"{calibration_source}; duty_cycle={float(duty_cycle):.3f}; "
                f"pc_scale={families_payload['purkinje_cell']['duty_scale_vs_reference']:.4f}"
            ),
        },
        "method_note": (
            "Phase-3 keeps the surrogate current architecture but replaces handwritten gains "
            "with a PySONIC-derived coefficient. Purkinje gain is non-zero; dentate direct gain "
            "remains zero until a pressure-dependent DCN PySONIC current map is available."
        ),
    }


def apply_calibration_to_config(config: dict) -> dict[str, object]:
    duty_cycle = _coerce_float(config.get("duty_cycle", 0.3), context="config:duty_cycle")
    result = calibrate_sonic_gains(duty_cycle)
    suggested = dict(result["suggested_config"])
    config.update(suggested)
    config["sonic_calibration_result"] = result
    config["sonic_calibration_result_json"] = json.dumps(result, ensure_ascii=False)
    return result


def write_calibration_json(output_path: Path | str = DEFAULT_REFERENCE_OUTPUT_JSON, *, duty_cycle: float = 0.3) -> Path:
    payload = calibrate_sonic_gains(float(duty_cycle))
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output
