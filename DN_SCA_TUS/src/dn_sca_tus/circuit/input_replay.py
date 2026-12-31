"""Physical-time input event replay shared by every condition and dt."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Mapping

import numpy as np

from ..cells import POPULATION_ORDER


@dataclass(frozen=True)
class ReplayCurrents:
    currents_pa: Mapping[str, np.ndarray]
    event_charge_expected_pa_ms: Mapping[str, float]
    event_charge_discrete_pa_ms: Mapping[str, float]


class InputReplay:
    """Create one timestamped event table and resample it for each simulation dt.

    Event timestamps and the OU noise trajectory are generated once from physical
    time. A simulation never re-draws Bernoulli events when dt changes.
    """

    def __init__(self, healthy: Mapping[str, object], *, duration_ms: float, seed: int) -> None:
        self.duration_ms = float(duration_ms)
        if self.duration_ms <= 0.0:
            raise ValueError("duration_ms must be positive")
        self.healthy = healthy
        inputs = healthy["inputs"]
        self.event_seed = int(inputs.get("event_seed", seed))
        self.noise_seed = int(inputs.get("noise_seed", seed + 1))
        self.base_dt_ms = float(inputs.get("noise_base_dt_ms", 0.1))
        if self.base_dt_ms <= 0.0:
            raise ValueError("noise_base_dt_ms must be positive")
        self.event_times_ms: dict[str, tuple[np.ndarray, ...]] = {}
        self.background_dc_pa: dict[str, float] = {}
        self.event_peak_pa: dict[str, float] = {}
        self.event_tau_ms: dict[str, float] = {}
        self.noise_base_times_ms = np.arange(0.0, self.duration_ms + 0.5 * self.base_dt_ms, self.base_dt_ms)
        self.noise_pa: dict[str, np.ndarray] = {}
        self._generate_events()
        self._generate_noise()
        self.common_input_hash = self._hash_inputs()

    def _generate_events(self) -> None:
        inputs = self.healthy["inputs"]
        rates = inputs["event_rates_hz"]
        peaks = inputs["event_peak_pa"]
        taus = inputs["event_kernel_tau_ms"]
        rng = np.random.default_rng(self.event_seed)
        for population in POPULATION_ORDER:
            count = int(self.healthy["populations"][population])
            rate = float(rates[population])
            if rate < 0.0:
                raise ValueError(f"event rate cannot be negative for {population}")
            peak = float(peaks[population])
            tau = float(taus[population])
            if peak < 0.0 or tau <= 0.0:
                raise ValueError(f"invalid event kernel for {population}")
            self.background_dc_pa[population] = float(inputs["background_dc_pa"][population])
            self.event_peak_pa[population] = peak
            self.event_tau_ms[population] = tau
            trains: list[np.ndarray] = []
            mean_interval = 1000.0 / rate if rate > 0.0 else np.inf
            for _ in range(count):
                if not np.isfinite(mean_interval):
                    trains.append(np.empty(0, dtype=float))
                    continue
                times: list[float] = []
                time_ms = float(rng.exponential(mean_interval))
                while time_ms < self.duration_ms:
                    times.append(time_ms)
                    time_ms += float(rng.exponential(mean_interval))
                trains.append(np.asarray(times, dtype=float))
            self.event_times_ms[population] = tuple(trains)

    def _generate_noise(self) -> None:
        inputs = self.healthy["inputs"]
        sd = float(inputs.get("noise_sd_pa", 0.0))
        tau = float(inputs.get("noise_corr_tau_ms", 5.0))
        if sd < 0.0 or tau <= 0.0:
            raise ValueError("noise_sd_pa must be nonnegative and noise_corr_tau_ms positive")
        rng = np.random.default_rng(self.noise_seed)
        phi = np.exp(-self.base_dt_ms / tau)
        innovation_sd = sd * np.sqrt(max(0.0, 1.0 - phi * phi))
        for population in POPULATION_ORDER:
            count = int(self.healthy["populations"][population])
            values = np.zeros((len(self.noise_base_times_ms), count), dtype=float)
            if sd > 0.0:
                values[0] = rng.normal(0.0, sd, size=count)
                for index in range(1, len(values)):
                    values[index] = phi * values[index - 1] + rng.normal(0.0, innovation_sd, size=count)
            self.noise_pa[population] = values

    def _hash_inputs(self) -> str:
        digest = hashlib.sha256()
        digest.update(json.dumps({"duration_ms": self.duration_ms, "base_dt_ms": self.base_dt_ms}, sort_keys=True).encode())
        for population in POPULATION_ORDER:
            digest.update(population.encode())
            digest.update(np.asarray([self.background_dc_pa[population], self.event_peak_pa[population], self.event_tau_ms[population]], dtype=np.float64).tobytes())
            for train in self.event_times_ms[population]:
                digest.update(train.astype(np.float64, copy=False).tobytes())
            digest.update(self.noise_pa[population].astype(np.float64, copy=False).tobytes())
        return digest.hexdigest()

    def event_table(self) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        for population in POPULATION_ORDER:
            for local_gid, train in enumerate(self.event_times_ms[population]):
                for time_ms in train:
                    rows.append({"source_population": population, "source_local_gid": local_gid, "t_ms": float(time_ms), "event_kind": "spike_replay"})
        return rows

    def currents_for_dt(self, dt_ms: float) -> ReplayCurrents:
        if dt_ms <= 0.0:
            raise ValueError("dt_ms must be positive")
        steps = int(np.ceil(self.duration_ms / dt_ms - 1e-12))
        times = np.arange(steps, dtype=float) * dt_ms
        outputs: dict[str, np.ndarray] = {}
        expected: dict[str, float] = {}
        discrete: dict[str, float] = {}
        for population in POPULATION_ORDER:
            count = int(self.healthy["populations"][population])
            values = np.full((steps, count), self.background_dc_pa[population], dtype=float)
            base_noise = self.noise_pa[population]
            if base_noise.size:
                for local_gid in range(count):
                    values[:, local_gid] += np.interp(times, self.noise_base_times_ms, base_noise[:, local_gid])
            peak = self.event_peak_pa[population]
            tau = self.event_tau_ms[population]
            expected_charge = 0.0
            discrete_event_charge = 0.0
            for local_gid, train in enumerate(self.event_times_ms[population]):
                for event_time in train:
                    first = max(0, int(np.ceil(event_time / dt_ms - 1e-12)))
                    if first >= steps:
                        continue
                    elapsed = times[first:] - event_time
                    kernel = peak * np.exp(-elapsed / tau)
                    values[first:, local_gid] += kernel
                    expected_charge += peak * tau * (1.0 - np.exp(-(self.duration_ms - event_time) / tau))
                    discrete_event_charge += float(kernel.sum() * dt_ms)
            outputs[population] = values
            expected[population] = float(expected_charge)
            discrete[population] = float(discrete_event_charge)
        return ReplayCurrents(outputs, expected, discrete)
