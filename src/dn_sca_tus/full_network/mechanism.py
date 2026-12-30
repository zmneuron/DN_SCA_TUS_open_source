from __future__ import annotations

"""Four-state mechanism exchange on the fixed full-network scaffold.

The exchange is an engineering decomposition.  It answers how much the
selected network readout changes when the input-side and intrinsic-side
parameter sets are swapped under identical numerical settings.  It cannot
identify which mechanism is biologically true without independent data.
"""

from dataclasses import asdict, dataclass, field
from fractions import Fraction
from typing import Mapping

import numpy as np

from .contrast_math import BASIS, precision_contract
from .contract import validate_manifest
from .exchange_checks import verify_state
from .readout_checks import registered_groups
from .runner import FullNetworkRunner, DiseaseProfile, _declared_ticks
from .endpoints import SPIKE_METRICS, cell_endpoints, decompose_cells, roster, summarize_cells
from .spec import FullNetworkManifest
from .tus import AcousticExposure
from .tus_bidirectional import AcousticCalibration
from .replay import CurrentDrive
from .synaptic_replay import CommonSynapticDrive, MultiChannelSynapticPlan
from . import exchange_origin
from .ports import PORT_METRICS, port_endpoints
from .source_ports import SOURCE_METRICS, source_endpoints
from .interval_support import interval_support


@dataclass(frozen=True)
class NetworkState:
    """One input/intrinsic combination for the four-state exchange."""

    name: str
    pathway_overrides: Mapping[str, float]
    intrinsic_overrides: Mapping[str, Mapping[str, float]]
    tus_route: str = "sham"
    exposure: AcousticExposure | None = None
    tus_gain_nS_per_pa: float = 0.0
    current_drive: CurrentDrive | None = None
    # Generic pressure-to-conductance fixtures remain synthetic until an
    # acoustic calibration exists. Keep this after current_drive to preserve
    # the pre-existing positional constructor contract.
    synthetic_opt_in: bool = False
    tus_signed_current_pa: Mapping[str, float] = field(default_factory=dict)
    tus_current_evidence_label: str = "pending"
    common_synaptic_drive: CommonSynapticDrive | None = None
    tus_acoustic_calibration: AcousticCalibration | None = None
    multi_synaptic_plan: MultiChannelSynapticPlan | None = None


@dataclass(frozen=True)
class NetworkMechanismResult:
    """Readouts and additive/interaction decomposition for one metric."""

    metric: str
    readouts: Mapping[str, float]
    population_readouts: Mapping[str, Mapping[str, Mapping[str, float]]]
    synaptic_readouts: Mapping[str, Mapping[str, object]]
    terminal_dose: Mapping[str, Mapping[str, float]]
    delta_input: float
    delta_intrinsic: float
    delta_total: float
    interaction: float
    decompositions: Mapping[str, Mapping]
    state_receipts: Mapping[str, Mapping]
    analysis_window_ms: tuple[float, float]
    input_comparison: Mapping[str, object]
    readout_scope: Mapping[str, object]
    interval_support: Mapping[str, object]
    evidence_label: str = "engineering_decomposition"
    biological_validation: bool = False
    animal_count: int = 0

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-safe receipt, preserving undefined metrics as null.

        Short engineering windows often leave interval metrics undefined. The
        Python representation uses NaN for those values, while JSON receipts
        must use ``null`` so downstream readers do not mistake NaN for a
        measured zero.
        """

        def normalize(value: object) -> object:
            if isinstance(value, float):
                return value if np.isfinite(value) else None
            if isinstance(value, Mapping):
                return {str(key): normalize(item) for key, item in value.items()}
            if isinstance(value, (list, tuple)):
                return [normalize(item) for item in value]
            return value

        return normalize(asdict(self))  # type: ignore[return-value]


def _run_state(
    manifest: FullNetworkManifest,
    state: NetworkState,
    *,
    seed: int,
    duration_ms: float,
    dt_ms: float,
    exchange_ms: float,
    record_inputs: bool = False,
    start_ms: float = 0.,
    membrane_solver: str = "euler",
) -> tuple[dict[str, object], dict[str, float]]:
    if any(c.parameter_overrides for c in manifest.conditions):
        raise ValueError("explicit exchange states cannot inherit implicit disease overrides")
    profiles = {}
    if state.pathway_overrides or state.intrinsic_overrides:
        profiles["SCA_unspecified"] = DiseaseProfile(state.name, state.pathway_overrides,
                                                     "hypothesis", state.intrinsic_overrides)
    runner = FullNetworkRunner(manifest, seed=seed, dt_ms=dt_ms, exchange_ms=exchange_ms,
                               disease_profiles=profiles,membrane_solver=membrane_solver)
    condition = "D_sham" if state.tus_route=="sham" else "D_TUS"
    receipt, raw = runner.run_raw(condition,duration_ms=duration_ms,tus_route_override=state.tus_route,
                                  exposure=state.exposure,tus_gain_nS_per_pa=state.tus_gain_nS_per_pa,
                                  synthetic_opt_in=state.synthetic_opt_in,
                                  tus_signed_current_pa=state.tus_signed_current_pa,
                                  tus_current_evidence_label=state.tus_current_evidence_label,
                                  tus_acoustic_calibration=state.tus_acoustic_calibration,
                                  current_drive=state.current_drive,
                                  common_synaptic_drive=state.common_synaptic_drive,
                                  multi_synaptic_plan=state.multi_synaptic_plan,
                                  record_inputs=record_inputs,observation_start_ms=start_ms)
    return raw,dict(receipt.terminal_window)


def _summarize_state(raw, start_ms=0., stop_ms=None):
    return summarize_cells(cell_endpoints(raw,start_ms,stop_ms),roster(raw))


def _summarize_multichannel_synaptic(raw: Mapping[str, object], *, start: int,
                                     stop: int, dt_ms: float) -> dict[str, object]:
    """Summarize delivered EPSC/IPSC packets without assigning pathway labels."""
    receipt = raw.get("receipt")
    if not isinstance(receipt, Mapping):
        raise ValueError("multi-channel readout requires a run receipt")
    delivery = receipt.get("multichannel_synaptic_delivery")
    if delivery is None:
        return {
            "present": False,
            "readout_scope": "no_native_multichannel_packet",
            "biological_validation": False,
            "animal_count": 0,
        }
    epsc = np.asarray(raw.get("native_multichannel_epsc_inward_pA"), dtype="<f8")
    ipsc = np.asarray(raw.get("native_multichannel_ipsc_inward_pA"), dtype="<f8")
    refractory = np.asarray(raw.get("native_multichannel_refractory"), dtype=np.uint8)
    if epsc.ndim != 2 or ipsc.shape != epsc.shape or refractory.shape != epsc.shape:
        raise ValueError("native multi-channel readout arrays have incompatible shapes")
    if not (0 <= start < stop <= epsc.shape[1]):
        raise ValueError("multi-channel readout window is outside the native packet")
    declaration = delivery.get("declaration")
    if not isinstance(declaration, Mapping):
        raise ValueError("native multi-channel receipt lacks its declaration")
    gids = tuple(int(value) for value in declaration.get("resolved_gids", ()))
    local_ids = tuple(int(value) for value in declaration.get("resolved_local_ids", ()))
    if len(gids) != epsc.shape[0] or len(local_ids) != epsc.shape[0]:
        raise ValueError("native multi-channel receipt target count differs from arrays")
    rows = []
    for index, (gid, local_id) in enumerate(zip(gids, local_ids)):
        e = epsc[index, start:stop]
        i = ipsc[index, start:stop]
        total = e + i
        excluded = refractory[index, start:stop].astype(bool)
        rows.append({
            "gid": gid,
            "local_id": local_id,
            "epsc_charge_pA_ms": float(np.sum(e) * dt_ms),
            "ipsc_charge_pA_ms": float(np.sum(i) * dt_ms),
            "total_charge_pA_ms": float(np.sum(total) * dt_ms),
            "epsc_absolute_charge_pA_ms": float(np.sum(np.abs(e)) * dt_ms),
            "ipsc_absolute_charge_pA_ms": float(np.sum(np.abs(i)) * dt_ms),
            "total_absolute_charge_pA_ms": float(np.sum(np.abs(total)) * dt_ms),
            "refractory_excluded_ticks": int(np.count_nonzero(excluded)),
            "window_ticks": int(stop - start),
        })
    return {
        "present": True,
        "schema": "mechanism-multichannel-synaptic-readout/1",
        "population": declaration.get("population"),
        "target_local_ids": list(declaration.get("target_local_ids", ())),
        "resolved_gids": list(gids),
        "evidence_label": declaration.get("evidence_label"),
        "readout_scope": "native_packet_engineering_summary",
        "analysis_window_ticks": [int(start), int(stop)],
        "dt_ms": float(dt_ms),
        "channels": rows,
        "biological_validation": False,
        "animal_count": 0,
        "source_attribution": "none_without_pathway_identity",
    }


def describe_readout(decompositions, population, metric, sample, n_cells):
    """Label the headline denominator, including equal-size but non-identical support."""
    group = decompositions[population][metric]
    common = group["common"]
    by_state = group["all"]["n"]
    aligned = all(n == common["n"] for n in by_state.values())
    selected = dict.fromkeys(by_state, common["n"]) if sample == "common" else dict(by_state)
    precision = precision_contract(metric)
    precision.pop("metric", None)
    return dict(schema="four-state-readout/4", contrast_basis=BASIS,
                population=population, metric=metric, sample=sample,
                n_cells=n_cells, state_denominators=by_state, selected_denominators=selected,
                n_common=common["n"], common_gid_sha256=common["gid_sha256"],
                same_available_gids=aligned,
                comparable_as_same_cells=common["n"]>0 and (sample=="common" or aligned),
                all_cells_included=common["n"]==n_cells,
                scope="within_one_setting", independent_animal_inference=False,
                causal_identification=False,
                **precision)


def four_network_exchange(manifest: FullNetworkManifest, **kwargs) -> NetworkMechanismResult:
    """Return all per-population endpoint contrasts. No data-derived disease effects."""
    return four_network_exchange_raw(manifest, **kwargs)[0]


def four_network_exchange_raw(
    manifest: FullNetworkManifest,
    *,
    disease_input: NetworkState,
    tus_input: NetworkState,
    disease_intrinsic: Mapping[str, Mapping[str, float]],
    tus_intrinsic: Mapping[str, Mapping[str, float]],
    seed: int = 20261219,
    duration_ms: float = 20.0,
    dt_ms: float = 0.1,
    exchange_ms: float = 0.5,
    metric: str = "spike_count",
    start_ms: float = 0.,
    record_inputs: bool = True,
    membrane_solver: str = "euler",
    comparison_mode: str = "engineering",
    readout_population: str = "total",
    readout_sample: str = "common",
) -> tuple[NetworkMechanismResult, dict]:
    """Run DD, UD, DU and UU with one fixed scaffold and one seed.

    ``disease_input`` and ``tus_input`` define the input-side state S.  The
    two intrinsic mappings define M.  The four readouts are
    ``DD=F(S_D,M_D)``, ``UD=F(S_U,M_D)``, ``DU=F(S_D,M_U)`` and
    ``UU=F(S_U,M_U)``. Supported readouts are total or population-level
    ``spike_count``, ``firing_rate_hz``, ``isi_cv``, ``cv2`` and
    ``long_pause_fraction``. Each contrast is rounded after exact reduction
    of represented cell values. Displayed means may already have rounded
    away a small difference. The headline uses the four-way
    intersection for the selected population within this setting. Specify
    readout_sample="all" to reproduce the legacy state-wise estimates. Both
    remain available under decompositions even when the intersection is empty.
    The optional same_replay mode requires
    an identical command on both arms. isolated_synthetic_exposure requires
    a nonzero synthetic drive integrated against a matched sham control.
    """
    if disease_input.intrinsic_overrides or tus_input.intrinsic_overrides:
        raise ValueError("declare intrinsic changes only on the intrinsic exchange axis")
    if metric not in SPIKE_METRICS and not (record_inputs and metric in PORT_METRICS+SOURCE_METRICS):
        raise ValueError(f"unsupported network mechanism metric: {metric}")
    validate_manifest(manifest)
    if (not isinstance(readout_population, str)
            or readout_population not in ("total", *manifest.population_counts)
            or not isinstance(readout_sample, str) or readout_sample not in ("common", "all")):
        raise ValueError("choose a registered readout population and common or all sample")
    declarations=exchange_origin.declare(comparison_mode,disease_input,tus_input)
    end = _declared_ticks(duration_ms, dt_ms)
    start = _declared_ticks(start_ms, dt_ms) if start_ms else 0
    if start >= end:
        raise ValueError("exchange observation window must contain at least one tick")
    window_ms = float((end - start) * Fraction(str(dt_ms)))
    states = {
        "DD": NetworkState(
            "DD", disease_input.pathway_overrides, disease_intrinsic,
            tus_route=disease_input.tus_route, exposure=disease_input.exposure,
            tus_gain_nS_per_pa=disease_input.tus_gain_nS_per_pa,
            synthetic_opt_in=disease_input.synthetic_opt_in,
            current_drive=disease_input.current_drive,
            tus_signed_current_pa=disease_input.tus_signed_current_pa,
            tus_current_evidence_label=disease_input.tus_current_evidence_label,
            common_synaptic_drive=disease_input.common_synaptic_drive,
            tus_acoustic_calibration=disease_input.tus_acoustic_calibration,
            multi_synaptic_plan=disease_input.multi_synaptic_plan,
        ),
        "UD": NetworkState(
            "UD", tus_input.pathway_overrides, disease_intrinsic,
            tus_route=tus_input.tus_route, exposure=tus_input.exposure,
            tus_gain_nS_per_pa=tus_input.tus_gain_nS_per_pa,
            synthetic_opt_in=tus_input.synthetic_opt_in,
            current_drive=tus_input.current_drive,
            tus_signed_current_pa=tus_input.tus_signed_current_pa,
            tus_current_evidence_label=tus_input.tus_current_evidence_label,
            common_synaptic_drive=tus_input.common_synaptic_drive,
            tus_acoustic_calibration=tus_input.tus_acoustic_calibration,
            multi_synaptic_plan=tus_input.multi_synaptic_plan,
        ),
        "DU": NetworkState(
            "DU", disease_input.pathway_overrides, tus_intrinsic,
            tus_route=disease_input.tus_route, exposure=disease_input.exposure,
            tus_gain_nS_per_pa=disease_input.tus_gain_nS_per_pa,
            synthetic_opt_in=disease_input.synthetic_opt_in,
            current_drive=disease_input.current_drive,
            tus_signed_current_pa=disease_input.tus_signed_current_pa,
            tus_current_evidence_label=disease_input.tus_current_evidence_label,
            common_synaptic_drive=disease_input.common_synaptic_drive,
            tus_acoustic_calibration=disease_input.tus_acoustic_calibration,
            multi_synaptic_plan=disease_input.multi_synaptic_plan,
        ),
        "UU": NetworkState(
            "UU", tus_input.pathway_overrides, tus_intrinsic,
            tus_route=tus_input.tus_route, exposure=tus_input.exposure,
            tus_gain_nS_per_pa=tus_input.tus_gain_nS_per_pa,
            synthetic_opt_in=tus_input.synthetic_opt_in,
            current_drive=tus_input.current_drive,
            tus_signed_current_pa=tus_input.tus_signed_current_pa,
            tus_current_evidence_label=tus_input.tus_current_evidence_label,
            common_synaptic_drive=tus_input.common_synaptic_drive,
            tus_acoustic_calibration=tus_input.tus_acoustic_calibration,
            multi_synaptic_plan=tus_input.multi_synaptic_plan,
        ),
    }
    raws, cells, receipts = {}, {}, {}
    groups = registered_groups(manifest)
    native = {}
    population_readouts: dict[str, Mapping[str, Mapping[str, float]]] = {}
    synaptic_readouts: dict[str, Mapping[str, object]] = {}
    dose: dict[str, Mapping[str, float]] = {}
    for name, state in states.items():
        raw, dose[name] = _run_state(
            manifest,
            state,
            seed=seed,
            duration_ms=duration_ms,
            dt_ms=dt_ms,
            exchange_ms=exchange_ms,record_inputs=record_inputs,start_ms=start_ms,
            membrane_solver=membrane_solver,
        )
        native[name] = verify_state(raw,dose[name],state,manifest,groups,seed=seed,dt_ms=dt_ms,
                                    exchange_ms=exchange_ms,start_ms=start_ms,duration_ms=duration_ms,
                                    start=start,stop=end,membrane_solver=membrane_solver,
                                    record_inputs=record_inputs)
        receipts[name]=raw["receipt"]
        raws[name]=raw
        synaptic_readouts[name] = _summarize_multichannel_synaptic(
            raw, start=start, stop=end, dt_ms=dt_ms
        )
        cells[name]=cell_endpoints(raw,start_ms)
        if record_inputs:
            cells[name].update(port_endpoints(raw["port_stats"],groups,dt_ms,window_ms))
            cells[name].update(source_endpoints(raw["port_sources"],groups,dt_ms,window_ms))
        summaries=summarize_cells(cells[name],groups)
        population_readouts[name]={p:v for p,v in summaries.items() if p!="total"}
    if len({r["graph"]["topology_sha256"] for r in receipts.values()})!=1:
        raise ValueError("four states used different graphs")
    for a,b,signature in (("DD","UD","effective_cells_sha256"),("DU","UU","effective_cells_sha256"),
                          ("DD","DU","effective_synapses_sha256"),("UD","UU","effective_synapses_sha256")):
        if receipts[a]["graph"][signature]!=receipts[b]["graph"][signature]:
            raise ValueError("exchange did not isolate the declared axis")
    comparison=exchange_origin.compare(comparison_mode,states,declarations,receipts,raws)
    if len(set(native.values()))!=1:
        raise ValueError("mixed metadata levels in one exchange")
    decompositions=decompose_cells(cells,groups)
    selected=decompositions[readout_population][metric][readout_sample]
    scope=describe_readout(decompositions,readout_population,metric,readout_sample,len(groups[readout_population]))
    scope.update(native_metadata_present=all(native.values()),registered_gid_blocks_checked=True)
    support=interval_support({(membrane_solver,dt_ms):cells},groups)
    return NetworkMechanismResult(
        metric=metric,readouts=selected["readouts"],population_readouts=population_readouts,
        synaptic_readouts=synaptic_readouts,terminal_dose=dose,
        delta_input=selected["delta_input"],delta_intrinsic=selected["delta_intrinsic"],
        delta_total=selected["delta_total"],interaction=selected["interaction"],
        decompositions=decompositions,state_receipts=receipts,analysis_window_ms=(start_ms,duration_ms),
        input_comparison=comparison,readout_scope=scope,interval_support=support,
    ),raws
