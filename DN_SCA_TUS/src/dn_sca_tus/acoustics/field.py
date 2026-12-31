from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping, Sequence


@dataclass(frozen=True)
class AcousticField:
    pressure_amplitude_pa: float
    pressure_reference_pa: float
    carrier_frequency_hz: float
    prf_hz: float
    pulse_width_ms: float
    train_duration_ms: float
    start_ms: float
    end_ms: float
    density_kg_m3: float = 1000.0
    sound_speed_m_s: float = 1500.0
    spatial_mode: str = "homogeneous_pressure_proxy"
    pressure_by_gid_pa: Mapping[int, float] | None = None

    def __post_init__(self) -> None:
        for name in ("pressure_amplitude_pa", "pressure_reference_pa", "carrier_frequency_hz", "prf_hz", "pulse_width_ms", "train_duration_ms", "density_kg_m3", "sound_speed_m_s"):
            value = float(getattr(self, name))
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must exceed start_ms")
        if not math.isclose(self.train_duration_ms, self.end_ms - self.start_ms, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("train_duration_ms must equal end_ms-start_ms")
        if self.pulse_width_ms > 1000.0 / self.prf_hz:
            raise ValueError("pulse width overlaps the next PRF period")
        if self.spatial_mode not in {"homogeneous_pressure_proxy", "per_gid_pressure"}:
            raise ValueError("unsupported spatial_mode")
        if self.spatial_mode == "per_gid_pressure" and not self.pressure_by_gid_pa:
            raise ValueError("per_gid_pressure requires pressure_by_gid_pa")

    @property
    def duty_cycle(self) -> float:
        return self.prf_hz * self.pulse_width_ms / 1000.0

    @property
    def intensity_sppa_w_m2(self) -> float:
        return self.pressure_amplitude_pa**2 / (2.0 * self.density_kg_m3 * self.sound_speed_m_s)

    @property
    def intensity_spta_w_m2(self) -> float:
        return self.duty_cycle * self.intensity_sppa_w_m2

    def envelope(self, time_ms: float) -> float:
        if time_ms < self.start_ms or time_ms >= self.end_ms:
            return 0.0
        phase_ms = (time_ms - self.start_ms) % (1000.0 / self.prf_hz)
        return 1.0 if phase_ms < self.pulse_width_ms else 0.0

    def pressure_for_gid(self, gid: int) -> float:
        if self.spatial_mode == "per_gid_pressure":
            if self.pressure_by_gid_pa is None or int(gid) not in self.pressure_by_gid_pa:
                raise KeyError(f"missing pressure for gid={gid}")
            pressure = float(self.pressure_by_gid_pa[int(gid)])
        else:
            pressure = self.pressure_amplitude_pa
        if not math.isfinite(pressure) or pressure < 0.0:
            raise ValueError("local pressure must be finite and nonnegative")
        return pressure

    def q_for_gid(self, gid: int, time_ms: float) -> float:
        pressure = self.pressure_for_gid(gid)
        return self.envelope(time_ms) * (pressure / self.pressure_reference_pa) ** 2

    def q(self, time_ms: float) -> float:
        return self.q_for_gid(0, time_ms)

    def metadata(self) -> dict[str, float | str]:
        return {
            "pressure_amplitude_pa": self.pressure_amplitude_pa,
            "pressure_reference_pa": self.pressure_reference_pa,
            "carrier_frequency_hz": self.carrier_frequency_hz,
            "prf_hz": self.prf_hz,
            "pulse_width_ms": self.pulse_width_ms,
            "train_duration_ms": self.train_duration_ms,
            "duty_cycle_fraction": self.duty_cycle,
            "intensity_sppa_w_m2": self.intensity_sppa_w_m2,
            "intensity_spta_w_m2": self.intensity_spta_w_m2,
            "spatial_mode": self.spatial_mode,
            "q_definition": "B(t)*(p_i/p_ref)^2",
            "q_units": "dimensionless_proxy",
        }
