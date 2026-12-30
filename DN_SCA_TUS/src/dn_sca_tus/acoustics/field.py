from __future__ import annotations

from dataclasses import dataclass
import math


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

    def __post_init__(self) -> None:
        for name in ("pressure_amplitude_pa", "pressure_reference_pa", "carrier_frequency_hz", "prf_hz", "pulse_width_ms", "train_duration_ms", "density_kg_m3", "sound_speed_m_s"):
            if float(getattr(self, name)) <= 0.0:
                raise ValueError(f"{name} must be positive")
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must exceed start_ms")
        if self.pulse_width_ms > 1000.0 / self.prf_hz:
            raise ValueError("pulse width overlaps the next PRF period")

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

    def q(self, time_ms: float) -> float:
        # Dimensionless pressure-squared proxy. q is not membrane tension.
        return self.envelope(time_ms) * (self.pressure_amplitude_pa / self.pressure_reference_pa) ** 2

    def metadata(self) -> dict[str, float | str]:
        return {
            "pressure_amplitude_pa": self.pressure_amplitude_pa,
            "pressure_reference_pa": self.pressure_reference_pa,
            "carrier_frequency_hz": self.carrier_frequency_hz,
            "prf_hz": self.prf_hz,
            "pulse_width_ms": self.pulse_width_ms,
            "duty_cycle_fraction": self.duty_cycle,
            "intensity_sppa_w_m2": self.intensity_sppa_w_m2,
            "intensity_spta_w_m2": self.intensity_spta_w_m2,
            "q_definition": "B(t)*(p_amp/p_ref)^2",
            "q_units": "dimensionless_proxy",
        }
