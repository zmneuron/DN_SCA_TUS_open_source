"""Signed, cell-type-specific TUS response contracts.

This is a calibration interface, not a claim that the uploaded voltage field is
an intracranial pressure map.  A transfer entry is usable for a network run
only after a target-cell response table supplies its own gain and polarity.
The default path therefore returns an unparameterized result.  Synthetic
entries are accepted only with ``synthetic_opt_in=True`` and are labelled as
engineering fixtures.

The module separates three ideas that were previously conflated:

* acoustic exposure (pressure, PRF, duty and duration),
* cell-type response (signed effective current), and
* network correction (which population should move in which direction).

No PC response is copied to dentate cells.  DN_E, DN_I_local and DN_I_NO each
require their own response row.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path
from typing import Mapping


TARGETS = frozenset({
    "PC_L", "Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "MF_L", "IO_L",
    "CFA_L23E_R",
})
ROUTE_ALLOWED_TARGETS = {
    "direct_lcn": frozenset({"Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L"}),
    "sensory_auditory": frozenset({"MF_L", "IO_L"}),
    "off_focus": frozenset({"PC_L", "IO_L", "CFA_L23E_R"}),
}
MODES = frozenset({"sham", "excite", "inhibit", "biphasic"})


@dataclass(frozen=True)
class CellTypeTransfer:
    """One independently calibrated transfer row for one cell population."""

    target_population: str
    gain_pA_per_pa: float
    polarity: int
    prf_min_hz: float
    prf_max_hz: float
    duty_min: float
    duty_max: float
    evidence_label: str = "pending"
    source_sha256: str | None = None
    frequency_min_khz: float = 100.0
    frequency_max_khz: float = 1000.0

    def validate(self) -> None:
        if self.target_population not in TARGETS:
            raise ValueError(f"unknown transfer target: {self.target_population}")
        if isinstance(self.polarity, bool) or self.polarity not in (-1, 0, 1):
            raise ValueError("polarity must be -1, 0 or +1")
        values = (self.gain_pA_per_pa, self.prf_min_hz, self.prf_max_hz,
                  self.duty_min, self.duty_max, self.frequency_min_khz,
                  self.frequency_max_khz)
        if any(isinstance(v, bool) for v in values) or not all(isfinite(float(v)) for v in values) or self.gain_pA_per_pa < 0:
            raise ValueError("transfer values must be finite and non-negative")
        if not 0 < self.prf_min_hz <= self.prf_max_hz or not 0 <= self.duty_min <= self.duty_max <= 1:
            raise ValueError("invalid PRF or duty range")
        if not 0 < self.frequency_min_khz <= self.frequency_max_khz:
            raise ValueError("invalid carrier-frequency range")
        if self.evidence_label not in {"pending", "synthetic", "cell_response", "animal"}:
            raise ValueError("unsupported transfer evidence label")
        if self.source_sha256 is not None and (len(self.source_sha256) != 64 or
                                                any(c not in "0123456789abcdef" for c in self.source_sha256)):
            raise ValueError("source_sha256 must be a lowercase SHA-256 digest")
        if self.evidence_label in {"cell_response", "animal"} and self.source_sha256 is None:
            raise ValueError("non-synthetic transfer rows require source_sha256")

    def validate_against_registry(self, registry: object, *, use: str = "tus_transfer") -> None:
        """Bind a non-synthetic transfer hash to a real, rechecked source file.

        The registry is intentionally explicit so archived synthetic fixtures
        keep their old constructor and evaluation semantics.  Production data
        ingestion should call this gate before accepting ``cell_response`` or
        ``animal`` rows.
        """
        self.validate()
        if self.evidence_label not in {"cell_response", "animal"}:
            return
        if self.source_sha256 is None:
            raise ValueError("non-synthetic transfer rows require source_sha256")
        from .provenance_registry import SourceHashRegistry
        resolved = registry if isinstance(registry, SourceHashRegistry) else SourceHashRegistry.from_json(Path(registry))
        resolved.require(self.source_sha256, use=use)


@dataclass(frozen=True)
class AcousticCalibration:
    """Protocol-matched acoustic provenance required for non-synthetic transfer.

    A cell-response table alone does not establish the pressure, field
    registration or thermal conditions that generated it.  This record keeps
    those evidence streams explicit and makes the non-synthetic path fail
    closed until they are all available.
    """

    route: str
    pressure_min_pa: float
    pressure_max_pa: float
    carrier_frequency_min_khz: float
    carrier_frequency_max_khz: float
    prf_min_hz: float
    prf_max_hz: float
    duty_min: float
    duty_max: float
    target_populations: tuple[str, ...]
    pressure_evidence_sha256: str
    field_evidence_sha256: str
    temperature_evidence_sha256: str
    calibration_protocol_sha256: str
    temperature_evidence_method: str
    temperature_rise_C: float
    evidence_label: str = "measured"

    @staticmethod
    def _require_hash(name: str, value: str) -> None:
        if (not isinstance(value, str) or len(value) != 64
                or any(char not in "0123456789abcdef" for char in value)):
            raise ValueError(f"{name} must be a lowercase SHA-256 digest")

    def validate(self) -> None:
        if self.route not in ROUTE_ALLOWED_TARGETS:
            raise ValueError("acoustic calibration route is not declared")
        if (not self.target_populations
                or len(set(self.target_populations)) != len(self.target_populations)
                or any(target not in ROUTE_ALLOWED_TARGETS[self.route]
                       for target in self.target_populations)):
            raise ValueError("acoustic calibration targets do not match the route")
        values = (
            self.pressure_min_pa, self.pressure_max_pa,
            self.carrier_frequency_min_khz, self.carrier_frequency_max_khz,
            self.prf_min_hz, self.prf_max_hz, self.duty_min, self.duty_max,
            self.temperature_rise_C,
        )
        if (any(isinstance(value, bool) for value in values)
                or not all(isfinite(float(value)) for value in values)
                or self.pressure_min_pa < 0
                or not 0 < self.pressure_min_pa <= self.pressure_max_pa
                or not 0 < self.carrier_frequency_min_khz <= self.carrier_frequency_max_khz
                or not 0 < self.prf_min_hz <= self.prf_max_hz
                or not 0 <= self.duty_min <= self.duty_max <= 1
                or self.temperature_rise_C < 0):
            raise ValueError("invalid acoustic calibration range or temperature")
        if self.temperature_evidence_method not in {
            "measured_in_situ", "validated_bioheat_simulation",
        }:
            raise ValueError("unsupported temperature evidence method")
        if self.evidence_label not in {"measured", "validated_simulation"}:
            raise ValueError("unsupported acoustic calibration evidence label")
        for name in (
            "pressure_evidence_sha256", "field_evidence_sha256",
            "temperature_evidence_sha256", "calibration_protocol_sha256",
        ):
            self._require_hash(name, getattr(self, name))

    def validate_request(self, request: "BidirectionalTUSRequest") -> None:
        self.validate()
        self.validate_exposure(
            route=request.route,
            pressure_pa=request.pressure_pa,
            carrier_frequency_khz=request.carrier_frequency_khz,
            pulse_repetition_hz=request.pulse_repetition_hz,
            duty_cycle=request.duty_cycle,
            target_population=request.targets[0],
            targets=request.targets,
        )

    def validate_exposure(
        self,
        *,
        route: str,
        pressure_pa: float,
        carrier_frequency_khz: float,
        pulse_repetition_hz: float,
        duty_cycle: float,
        target_population: str,
        targets: tuple[str, ...] | list[str],
    ) -> None:
        """Validate a low-level runner exposure against this provenance record.

        The runner does not receive a ``BidirectionalTUSRequest``.  Keeping this
        check on the calibration object prevents a raw signed-current call from
        bypassing the same route, range, and target checks used by the public
        transfer evaluator.
        """
        self.validate()
        if (route != self.route
                or not self.pressure_min_pa <= pressure_pa <= self.pressure_max_pa
                or not self.carrier_frequency_min_khz <= carrier_frequency_khz <= self.carrier_frequency_max_khz
                or not self.prf_min_hz <= pulse_repetition_hz <= self.prf_max_hz
                or not self.duty_min <= duty_cycle <= self.duty_max
                or target_population not in self.target_populations
                or not set(targets).issubset(self.target_populations)):
            raise ValueError("exposure is outside acoustic calibration")


@dataclass(frozen=True)
class BidirectionalTUSRequest:
    route: str
    mode: str
    pressure_pa: float
    carrier_frequency_khz: float
    pulse_repetition_hz: float
    duty_cycle: float
    duration_ms: float
    targets: tuple[str, ...]
    synthetic_opt_in: bool = False

    def validate(self) -> None:
        if self.route not in {"direct_lcn", "sensory_auditory", "off_focus"}:
            raise ValueError("bidirectional request must use a non-sham declared route")
        if self.mode not in MODES - {"sham"}:
            raise ValueError("request mode must be excite, inhibit or biphasic")
        vals = (self.pressure_pa, self.carrier_frequency_khz, self.pulse_repetition_hz,
                self.duty_cycle, self.duration_ms)
        if (any(isinstance(v, bool) for v in vals)
                or not all(isfinite(float(v)) for v in vals)
                or self.pressure_pa < 0 or self.carrier_frequency_khz <= 0
                or self.pulse_repetition_hz <= 0 or not 0 < self.duty_cycle <= 1
                or self.duration_ms <= 0):
            raise ValueError("invalid acoustic request")
        if not self.targets or any(target not in TARGETS for target in self.targets) or len(set(self.targets)) != len(self.targets):
            raise ValueError("targets must be a nonempty unique population list")
        if not isinstance(self.synthetic_opt_in, bool):
            raise ValueError("synthetic_opt_in must be a boolean")
        allowed = ROUTE_ALLOWED_TARGETS[self.route]
        if any(target not in allowed for target in self.targets):
            raise ValueError(
                f"{self.route} targets must be selected from the declared route populations"
            )


@dataclass(frozen=True)
class BidirectionalTUSResult:
    request: Mapping[str, object]
    status: str
    signed_current_pa: Mapping[str, float]
    transfer_rows: Mapping[str, Mapping[str, object]]
    evidence_label: str
    direct_cell_effect_claim: bool = False
    biological_validation: bool = False
    acoustic_calibration: Mapping[str, object] | None = None

    def receipt(self) -> dict[str, object]:
        return {"schema": "bidirectional-tus-transfer/1", **asdict(self)}


def evaluate_bidirectional_tus(
    request: BidirectionalTUSRequest,
    transfers: Mapping[str, CellTypeTransfer] | None = None,
    acoustic_calibration: AcousticCalibration | None = None,
    source_registry: object | None = None,
) -> BidirectionalTUSResult:
    """Evaluate a signed transfer without silently inventing missing rows.

    ``biphasic`` is represented as a zero net current here because its two
    phases need a separate waveform and recovery measurement.  The result is
    therefore a scheduling request, not a fitted dose.
    """

    request.validate()
    transfers = dict(transfers or {})
    for key, row in transfers.items():
        if key != row.target_population:
            raise ValueError("transfer mapping key does not match target_population")
        row.validate()
        if source_registry is not None:
            row.validate_against_registry(source_registry)
    rows = {target: transfers[target] for target in request.targets if target in transfers}
    missing = sorted(set(request.targets) - set(rows))
    if missing:
        return BidirectionalTUSResult(
            request=asdict(request), status="unparameterized_missing_cell_transfer",
            signed_current_pa={target: 0.0 for target in request.targets},
            transfer_rows={target: {} for target in missing}, evidence_label="pending",
        )
    if not request.synthetic_opt_in and any(row.evidence_label == "synthetic" for row in rows.values()):
        raise ValueError("synthetic transfer rows require synthetic_opt_in=True")
    labels = {row.evidence_label for row in rows.values()}
    if len(labels) > 1:
        raise ValueError("transfer rows must use one evidence label")
    pending = sorted(target for target, row in rows.items() if row.evidence_label == "pending")
    if pending:
        return BidirectionalTUSResult(
            request=asdict(request), status="unparameterized_pending_cell_transfer",
            signed_current_pa={target: 0.0 for target in request.targets},
            transfer_rows={target: asdict(rows[target]) if target in rows else {} for target in request.targets},
            evidence_label="pending",
        )
    if labels.intersection({"cell_response", "animal"}):
        if acoustic_calibration is None:
            return BidirectionalTUSResult(
                request=asdict(request),
                status="unparameterized_missing_acoustic_calibration",
                signed_current_pa={target: 0.0 for target in request.targets},
                transfer_rows={target: asdict(rows[target]) for target in request.targets},
                evidence_label="pending",
            )
        acoustic_calibration.validate_request(request)
    currents: dict[str, float] = {}
    for target, row in rows.items():
        if (not row.frequency_min_khz <= request.carrier_frequency_khz <= row.frequency_max_khz
                or not row.prf_min_hz <= request.pulse_repetition_hz <= row.prf_max_hz
                or not row.duty_min <= request.duty_cycle <= row.duty_max):
            currents[target] = 0.0
            continue
        sign = {"excite": 1, "inhibit": -1, "biphasic": 0}[request.mode]
        currents[target] = float(sign * row.polarity * row.gain_pA_per_pa * request.pressure_pa)
    label = next(iter(labels))
    status = "parameterized_signed_transfer" if request.mode != "biphasic" else "biphasic_waveform_required"
    return BidirectionalTUSResult(
        request=asdict(request), status=status, signed_current_pa=currents,
        transfer_rows={target: asdict(row) for target, row in rows.items()},
        evidence_label=label,
        acoustic_calibration=(
            asdict(acoustic_calibration) if acoustic_calibration is not None else None
        ),
    )


def network_correction_targets() -> dict[str, dict[str, str]]:
    """Return the directionally testable control options for the PC-loss axis."""

    return {
        "pc_facilitation": {
            "target": "PC_L",
            "desired_effect": "increase effective PC inhibition onto Lat_E and Lat_I populations",
            "readout": "PC firing, PC-evoked Lat_E IPSC, Lat_E rate and ISI-CV",
        },
        "dn_e_inhibition": {
            "target": "Lat_E_L",
            "desired_effect": "reduce excessive Lat_E output directly",
            "readout": "Lat_E rate, CV2, long pauses and Lat_E→VL output",
        },
        "dn_local_i_facilitation": {
            "target": "Lat_I_local_L",
            "desired_effect": "increase local inhibitory feedback onto Lat_E",
            "readout": "Lat_I_local rate, Lat_I_local→Lat_E IPSC and Lat_E rate",
        },
        "dn_no_i_facilitation": {
            "target": "Lat_I_NO_L",
            "desired_effect": "increase NO inhibition of IO only if the loop is excessive",
            "readout": "Lat_I_NO rate, IO rate and IO→Lat_E collateral drive",
        },
    }

