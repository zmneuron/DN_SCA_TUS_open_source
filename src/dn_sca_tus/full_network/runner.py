from __future__ import annotations

"""Condition runner for the reconstructed network.

The backend and canonical manifest now share the same fixed 2,576-cell,
50-pathway scaffold.  Counts remain reduced-network engineering counts and do
not represent a measured number of cells in an individual mouse.  Strict mode
keeps the manifest/backend identity check enabled for future edits.
"""

from dataclasses import dataclass, asdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import json
from typing import Callable, Mapping, Sequence

import numpy as np

from .backend import NeuralCircuit
from .backend.neural import MEMBRANE_SOLVERS, MODES, _finite, _integer, _ticks
from .backend_capability import inspect_canonical_backend
from .contract import validate_manifest, verify_backend
from .behavior import BehaviorMetrics
from .ports import observe_meta
from .source_ports import verify_sources
from .terminal import Projection
from .motor import CommandClock, MotorRecorder
from .replay import CurrentDrive, verify_delivery
from .synaptic_replay import (
    CommonSynapticDrive, MultiChannelSynapticPlan,
    expand_multichannel_synaptic_plan, verify_common_delivery,
    verify_multichannel_delivery,
)
from .disease import DiseaseProfile, resolve_hypothesis
from .conditions import assert_same_scaffold, make_condition_run
from .spec import FullNetworkManifest
from .tus import AcousticExposure, ExposureSchedule, pulse_overlap_fraction
from .tus_bidirectional import AcousticCalibration
from .mechanistic_backend_adapter import (
    NetworkConductancePacket,
    expand_binding_to_network_packet,
)
from .mechanistic_orchestrator import (
    build_canonical_mechanistic_binding,
    MechanisticOrchestrationError,
)
from ..stimulation.state_bank import MechanismStateBank


@dataclass(frozen=True)
class RunReceipt:
    model_id: str
    condition: str
    seed: int
    duration_ms: float
    manifest_total_cells: int
    dynamic_backend_cells: int
    dynamic_backend_edges: int
    dynamic_backend_pathways: int
    registered_backend_edges: int
    backend_status: str
    disease_profile: str
    disease_status: str
    tus_route: str
    tus_gain_nS_per_pa: float
    n_spikes: int
    terminal_dose: Mapping[str, float]
    terminal_window: Mapping[str, float]
    terminal_window_ms: list[float]
    numerics: Mapping[str, object]
    behavior: Mapping[str, object]
    tus_active_blocks: int
    tus_active_time_fraction: float
    tus_active_fraction: float
    tus_effective_blocks: float
    tus_signed_current_pa: Mapping[str, float]
    tus_current_evidence_label: str
    tus_signed_current_delivery: Mapping[str, object]
    evidence_label: str
    graph: Mapping[str, object]
    spike_sha256: str
    dt_ms: float
    exchange_ms: float
    mode: str
    exposure_delivery: Mapping[str, object]
    population_spike_counts: Mapping[str, int]
    overrides: Mapping[str, object]
    external_input_sha256: str
    command_clock: Mapping[str, object]
    motor_output: Mapping[str, object]
    port_observation: Mapping[str, object] | None
    waveform_drive: Mapping[str, object] | None
    terminal_readout: str = "Lat_E_L_to_VL_R_conductance_not_acoustic_dose"
    terminal_scope: str = "terminal_dose full run, terminal_window arrivals [start,stop), area (start,stop]"
    biological_validation: bool = False
    animal_count: int = 0
    terminal_projection: Mapping[str, object] | None = None
    tus_acoustic_provenance: Mapping[str, object] | None = None
    mechanistic_conductance_delivery: Mapping[str, object] | None = None
    multichannel_synaptic_delivery: Mapping[str, object] | None = None


@dataclass(frozen=True)
class TusGainProfile:
    route: str
    target_gains_nS_per_pa: Mapping[str, float]
    evidence_label: str = "pending"


def _declared_ticks(ms, step_ms):
    ticks = _ticks(ms,step_ms)
    if Fraction(str(ms)) != ticks * Fraction(str(step_ms)):
        raise ValueError("declared duration is not an exact multiple of the time step")
    return ticks


@dataclass(frozen=True, init=False, slots=True, eq=False)
class FullNetworkRunner:
    """Run one condition on a fixed graph and emit a provenance receipt."""

    manifest: FullNetworkManifest
    seed: int
    mode: str
    membrane_solver: str
    dt_ms: float
    exchange_ms: float
    ticks_per_block: int
    strict: bool
    _profile: DiseaseProfile | None
    _profile_source: str | None

    def __init__(
        self,
        manifest: FullNetworkManifest,
        *,
        seed: int | None = None,
        mode: str = "MP",
        dt_ms: float | None = None,
        exchange_ms: float = 0.5,
        membrane_solver: str = "euler",
        strict: bool = True,
        disease_overrides: Mapping[str, float] | None = None,
        disease_profiles: Mapping[str, DiseaseProfile] | None = None,
    ) -> None:
        validate_manifest(manifest)
        assert_same_scaffold(manifest)
        object.__setattr__(self,"manifest",manifest)
        object.__setattr__(self,"seed",_integer(manifest.seed if seed is None else seed, "seed", 0, 2**64))
        if mode not in MODES:
            raise ValueError("unknown neural mode")
        object.__setattr__(self,"mode",mode)
        if membrane_solver not in MEMBRANE_SOLVERS:
            raise ValueError("unknown membrane solver")
        object.__setattr__(self,"membrane_solver",membrane_solver)
        dt_ms = manifest.dt_ms if dt_ms is None else dt_ms
        object.__setattr__(self,"ticks_per_block",_declared_ticks(exchange_ms,dt_ms))
        object.__setattr__(self,"dt_ms",float(dt_ms))
        object.__setattr__(self,"exchange_ms",float(exchange_ms))
        # Keep the old keyword for callers. No entry point can bypass graph checks.
        object.__setattr__(self,"strict",True)
        profile, source = resolve_hypothesis(manifest, disease_profiles, disease_overrides)
        object.__setattr__(self,"_profile",profile)
        object.__setattr__(self,"_profile_source",source)

    def _verify_backend_settings(self, backend):
        if ((backend.seed, backend.structure_seed, backend.mode, backend.membrane_solver,
             backend.dt_ms, backend.exchange_ms, backend._nstep) !=
                (self.seed, self.manifest.seed, self.mode, self.membrane_solver,
                 self.dt_ms, self.exchange_ms, self.ticks_per_block)):
            raise RuntimeError("backend settings differ from runner configuration")

    def _backend(self, overrides, intrinsic_overrides=None):
        backend = NeuralCircuit(seed=self.seed, structure_seed=self.manifest.seed, mode=self.mode,
                                dt_ms=self.dt_ms, exchange_ms=self.exchange_ms, overrides=overrides,
                                intrinsic_overrides=intrinsic_overrides, membrane_solver=self.membrane_solver)
        try:
            if backend.membrane_solver != self.membrane_solver:
                raise RuntimeError("native membrane scheme differs from the declared solver")
            backend.verified_graph = verify_backend(self.manifest,backend,overrides,
                                                    intrinsic_overrides=intrinsic_overrides)
        except Exception:
            backend.close()
            raise
        return backend

    def run(self, condition_name: str, **kwargs) -> RunReceipt:
        return self.run_raw(condition_name, **kwargs)[0]

    def run_raw(
        self,
        condition_name: str,
        *,
        duration_ms: float = 100.0,
        exposure: AcousticExposure | None = None,
        tus_gain_nS_per_pa: float = 0.0,
        synthetic_opt_in: bool = False,
        tus_signed_current_pa: Mapping[str, float] | None = None,
        tus_current_evidence_label: str = "pending",
        tus_acoustic_calibration: AcousticCalibration | None = None,
        conductance_binding: object | None = None,
        mechanism_protocol_source: object | None = None,
        mechanism_mode: str = "direct_only",
        mechanism_evidence_mode: str = "hypothesis-only",
        mechanism_opt_in: bool = False,
        mechanism_state_bank: MechanismStateBank | None = None,
        mechanism_state_run_id: str | None = None,
        mechanism_state_tau_ms: Mapping[str, float | None] | None = None,
        tus_event_step_ms: float | None = None,
        input_provider: Callable[[float], tuple[np.ndarray, float, np.ndarray, np.ndarray]] | None = None,
        input_sampling: str = "neural_step",
        record_motor: bool = False,
        behavior_events: Sequence[Mapping[str, object]] = (),
        tus_route_override: str | None = None,
        output: str | Path | None = None,
        current_drive: CurrentDrive | None = None,
        common_synaptic_drive: CommonSynapticDrive | None = None,
        multi_synaptic_plan: MultiChannelSynapticPlan | None = None,
        record_inputs: bool = False,
        observation_start_ms: float = 0.,
    ) -> tuple[RunReceipt, dict]:
        """Run one verified condition with raw events available for independent replay.

        Changing external commands are sampled at neural left edges. Pass
        input_sampling="exchange_hold" only for sources intentionally held for
        a whole exchange block. No command samples imply no body coupling.
        The optional synthetic event bin fixes physical input times across
        neural grids. Its width must divide one exchange block exactly.
        A nonzero generic ``tus_gain_nS_per_pa`` is an engineering-only
        synthetic conductance and requires ``synthetic_opt_in=True``. This
        permission does not provide acoustic calibration or biological
        validation.
        """
        condition = make_condition_run(self.manifest, condition_name)
        n_blocks = _declared_ticks(duration_ms, self.exchange_ms)
        n_ticks = _declared_ticks(duration_ms, self.dt_ms)
        if n_blocks*self.ticks_per_block != n_ticks:
            raise ValueError("inconsistent neural and exchange clocks")
        if not isinstance(record_motor,bool):
            raise ValueError("record_motor must be a boolean")
        if not isinstance(record_inputs,bool):
            raise ValueError("record_inputs must be a boolean")
        if type(synthetic_opt_in) is not bool:
            raise ValueError("synthetic_opt_in must be a boolean")
        if type(mechanism_opt_in) is not bool:
            raise ValueError("mechanism_opt_in must be a boolean")
        if not _finite(observation_start_ms) or observation_start_ms < 0:
            raise ValueError("invalid observation start in ms")
        observe_at = _declared_ticks(observation_start_ms,self.exchange_ms) if observation_start_ms else 0
        source_start = _declared_ticks(observation_start_ms,self.dt_ms) if observation_start_ms else 0
        if observe_at>=n_blocks:
            raise ValueError("input recording window must have positive duration")
        route = condition.tus_route if tus_route_override is None else tus_route_override
        routes = {r.route:r for r in self.manifest.tus_routes}
        if route not in routes or (route == "sham") != condition.name.endswith("_sham"):
            raise ValueError("unknown route or sham/TUS mismatch")
        mechanism_orchestration = None
        if mechanism_protocol_source is not None:
            if not mechanism_opt_in:
                raise ValueError(
                    "mechanism_protocol_source requires explicit mechanism_opt_in=True; "
                    "hypothesis-only mechanisms are never implicit"
                )
            if conductance_binding is not None:
                raise ValueError(
                    "provide either mechanism_protocol_source or conductance_binding, not both"
                )
            if exposure is None or route == "sham":
                raise ValueError(
                    "mechanism_protocol_source requires a non-sham acoustic exposure"
                )
            try:
                _plan, conductance_binding, mechanism_orchestration = (
                    build_canonical_mechanistic_binding(
                        mechanism_protocol_source,
                        mode=mechanism_mode,
                        duration_ms=duration_ms,
                        runner_dt_ms=self.dt_ms,
                        exposure=exposure,
                        evidence_mode=mechanism_evidence_mode,
                    )
                )
                # The canonical runner currently transports membrane conductances.
                # A sensory-rate trace must not be silently dropped at this boundary.
                if np.any(np.asarray(_plan.sensory_rate_hz, dtype="<f8") != 0.0):
                    raise MechanisticOrchestrationError(
                        "canonical runner has no sensory-rate transport; use direct_only "
                        "until a sensory adapter is explicitly implemented"
                    )
                conductance_binding.require_ready()
            except Exception as exc:
                if isinstance(exc, ValueError):
                    raise
                raise ValueError(f"mechanistic protocol orchestration failed: {exc}") from exc
        if conductance_binding is not None and not mechanism_opt_in:
            raise ValueError(
                "conductance_binding requires explicit mechanism_opt_in=True; "
                "manual hypothesis-only bindings are never implicit"
            )
        if sum(value is not None for value in
               (current_drive, common_synaptic_drive, multi_synaptic_plan)) > 1:
            raise ValueError("choose only one synaptic replay mode")
        if multi_synaptic_plan is not None and exposure is not None and route != "sham":
            raise ValueError("multi-channel replay cannot be combined with an active TUS route")
        schedule = ExposureSchedule(routes[route], exposure, tus_gain_nS_per_pa, self.dt_ms,
                                    self.ticks_per_block, n_blocks, verify_native=True,
                                    event_step_ms=tus_event_step_ms)
        # Signed population currents are a separate, explicitly calibrated
        # transfer path.  They are inward-positive pA at the native membrane
        # interface.  A nonzero value is never accepted without an explicit
        # evidence label, and every target must be declared by the selected
        # route.  This keeps a synthetic bidirectional probe from silently
        # becoming a treatment dose.
        signed_current = dict(tus_signed_current_pa or {})
        if conductance_binding is not None and (signed_current or float(tus_gain_nS_per_pa) != 0.0):
            raise ValueError("conductance_binding cannot be combined with signed-current or generic TUS gain")
        if multi_synaptic_plan is not None and (conductance_binding is not None or signed_current
                                                or float(tus_gain_nS_per_pa) != 0.0):
            raise ValueError("multi-channel replay cannot be combined with TUS delivery")
        if conductance_binding is not None and (exposure is None or route == "sham"):
            raise ValueError("conductance_binding requires a non-sham acoustic exposure")
        acoustic_provenance = None
        if not isinstance(tus_current_evidence_label, str) or tus_current_evidence_label not in {
                "pending", "synthetic", "cell_response", "animal"}:
            raise ValueError("unsupported TUS current evidence label")
        if signed_current:
            if exposure is None or route == "sham":
                raise ValueError("signed TUS current requires a non-sham acoustic exposure")
            if input_sampling != "neural_step":
                raise ValueError("signed TUS current requires neural_step sampling")
            declared = set(routes[route].target_populations)
            if set(signed_current) - declared:
                raise ValueError("signed TUS current target is not declared by the selected route")
            if any(not isinstance(value, (int, float)) or isinstance(value, bool)
                   or not np.isfinite(float(value)) for value in signed_current.values()):
                raise ValueError("signed TUS currents must be finite numeric pA values")
            if any(float(value) != 0.0 for value in signed_current.values()) and tus_current_evidence_label == "pending":
                raise ValueError("nonzero signed TUS current requires an explicit evidence label")
            # The runner currently accepts one representative AcousticExposure
            # target.  Do not let lower-level callers bypass the route-control
            # guard by supplying several non-synthetic cell responses without
            # a population-wise field map.
            if (tus_current_evidence_label in {"cell_response", "animal"}
                    and len(signed_current) > 1):
                raise ValueError(
                    "population-wise acoustic field map is required for multi-target non-synthetic route control"
                )
            if tus_current_evidence_label in {"cell_response", "animal"}:
                if not isinstance(tus_acoustic_calibration, AcousticCalibration):
                    raise ValueError(
                        "non-synthetic signed TUS current requires an explicit acoustic calibration"
                    )
                if exposure is None:
                    raise ValueError("non-synthetic signed TUS current requires an acoustic exposure")
                tus_acoustic_calibration.validate_exposure(
                    route=route,
                    pressure_pa=exposure.pressure_pa,
                    carrier_frequency_khz=exposure.carrier_frequency_khz,
                    pulse_repetition_hz=exposure.pulse_repetition_hz,
                    duty_cycle=exposure.duty_cycle,
                    target_population=exposure.target_population,
                    targets=tuple(signed_current),
                )
                acoustic_provenance = asdict(tus_acoustic_calibration)
            elif tus_acoustic_calibration is not None:
                raise ValueError(
                    "acoustic calibration is only valid for non-synthetic signed TUS current"
                )
        elif tus_current_evidence_label != "pending":
            raise ValueError("TUS current evidence label requires signed current rows")
        elif tus_acoustic_calibration is not None:
            raise ValueError("acoustic calibration requires signed TUS current rows")
        if float(tus_gain_nS_per_pa) != 0.0 and not synthetic_opt_in:
            raise ValueError(
                "generic TUS conductance is synthetic until acoustic calibration; "
                "pass synthetic_opt_in=True"
            )
        disease = condition.name.startswith("D_")
        profile = self._profile if disease else None
        overrides = dict(profile.pathway_overrides) if profile else {}
        intrinsic = {pop: dict(fields) for pop, fields in profile.intrinsic_overrides.items()} if profile else {}
        hypothesis = profile is not None
        if output is not None and Path(output).exists():
            raise FileExistsError(output)
        if behavior_events:
            raise ValueError("score external annotations separately from network-generated behavior")
        behavior = asdict(BehaviorMetrics())
        clock = CommandClock(input_provider,input_sampling,self.ticks_per_block,self.dt_ms,
                             force_neural_step=bool(signed_current) or conductance_binding is not None
                             or multi_synaptic_plan is not None)
        motor = MotorRecorder(n_blocks,self.ticks_per_block,record_motor)
        backend = self._backend(overrides, intrinsic)
        try:
            self._verify_backend_settings(backend)
            conductance_packet: NetworkConductancePacket | None = None
            if conductance_binding is not None:
                conductance_packet = expand_binding_to_network_packet(
                    conductance_binding,
                    population_gids={
                        name: backend.population_gids(name)
                        for name in ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")
                    },
                    dt_ms=self.dt_ms,
                    n_ticks=n_ticks,
                    state_bank=mechanism_state_bank,
                    run_id=mechanism_state_run_id,
                    state_tau_ms=mechanism_state_tau_ms,
                )
            elif mechanism_state_bank is not None or mechanism_state_run_id is not None or mechanism_state_tau_ms is not None:
                raise ValueError(
                    "mechanism state registry requires an explicit conductance_binding"
                )
            multi_synaptic_packet = None
            if multi_synaptic_plan is not None:
                multi_synaptic_packet = expand_multichannel_synaptic_plan(
                    multi_synaptic_plan, backend=backend, condition=condition.name,
                    duration_ms=duration_ms, capability=inspect_canonical_backend(),
                )
            projection = Projection.capture(backend)
            wave_info=None
            component_traces=None
            multi_info = None
            multi_refractory = None
            multi_charge = None
            if record_inputs:
                backend.track_port_sources(source_start)
            if current_drive is not None:
                if not isinstance(current_drive,CurrentDrive):
                    raise ValueError("only a single validated CurrentDrive is accepted")
                gid,trace,wave_info=current_drive.plan(backend,condition.name,duration_ms)
                backend.observe_waveform(gid,len(trace))
            elif common_synaptic_drive is not None:
                if not isinstance(common_synaptic_drive,CommonSynapticDrive):
                    raise ValueError("common_synaptic_drive must be a validated paired drive")
                gid,trace,wave_info,component_traces=common_synaptic_drive.plan(
                    backend,condition.name,duration_ms)
                backend.observe_waveform(gid,len(trace))
            elif multi_synaptic_packet is not None:
                multi_info = multi_synaptic_packet.receipt()
                multi_refractory = np.zeros(
                    (multi_synaptic_packet.target_gids.size, n_ticks), dtype=np.uint8
                )
                multi_charge = np.zeros((multi_synaptic_packet.target_gids.size, 4), dtype=np.float64)
            current_gids = {
                population: backend.population_gids(population)
                for population, value in signed_current.items() if float(value) != 0.0
            }
            current_active_steps = 0
            current_envelope_sum = 0.0
            current_charge = {population: 0.0 for population in current_gids}
            conductance_calls = 0
            for block in range(n_blocks):
                if block == observe_at:
                    if backend._tick != source_start:
                        raise RuntimeError("terminal reset does not match declared window")
                    backend.begin_terminal_window()
                    if record_inputs:
                        backend.observe_ports()
                schedule.deliver(backend,block)
                for _ in range(self.ticks_per_block//clock.span):
                    offset=backend._tick
                    args=clock.request(offset)
                    wave=None if (current_drive is None and common_synaptic_drive is None) else (gid,trace[offset:offset+clock.span])
                    dc = None
                    if current_gids:
                        # Reconstruct the physical left edge from an exact
                        # tick fraction before converting to float.  Repeated
                        # binary multiplication (0.1 * 3, etc.) can otherwise
                        # trip the gate's one-ULP boundary guard.
                        step_start_ms = float(Fraction(offset) * Fraction(str(self.dt_ms)))
                        fraction = pulse_overlap_fraction(step_start_ms, self.dt_ms, exposure)
                        current_envelope_sum += fraction
                        current_active_steps += int(fraction > 0.0)
                        if fraction:
                            dc = np.zeros(len(backend.cells), dtype=np.float64)
                            for population, gids in current_gids.items():
                                dc[gids] = float(signed_current[population]) * fraction
                                current_charge[population] += float(signed_current[population]) * fraction * self.dt_ms
                    if multi_synaptic_packet is not None:
                        packet_slice = slice(offset, offset + clock.span)
                        pools, refractory, charges = backend.advance_multi_synaptic(
                            *args,
                            target_gids=multi_synaptic_packet.target_gids,
                            epsc_inward_pA=multi_synaptic_packet.epsc_inward_pA[:, packet_slice],
                            ipsc_inward_pA=multi_synaptic_packet.ipsc_inward_pA[:, packet_slice],
                            dc_pA=dc,
                            neural_steps=clock.span,
                        )
                        multi_refractory[:, packet_slice] = refractory
                        multi_charge += charges
                    elif conductance_packet is None:
                        pools = backend.advance(
                            *args, dc_pA=dc, step_current_pA=wave,
                            neural_steps=clock.span,
                        )
                    else:
                        packet_slice = slice(offset, offset + clock.span)
                        pools, _refractory = backend.advance_conductance(
                            *args,
                            target_gids=conductance_packet.target_gids,
                            g_fast_ns=conductance_packet.g_fast_ns[:, packet_slice],
                            g_k_us_ns=conductance_packet.g_k_us_ns[:, packet_slice],
                            g_gaba_tonic_ns=conductance_packet.g_gaba_tonic_ns[:, packet_slice],
                            e_fast_mv=conductance_packet.e_fast_mv,
                            e_k_us_mv=conductance_packet.e_k_us_mv,
                            e_gaba_tonic_mv=conductance_packet.e_gaba_tonic_mv,
                            dc_pA=dc,
                            neural_steps=clock.span,
                        )
                        conductance_calls += 1
                    clock.applied(backend._input,args[1])
                    motor.consume(pools,backend.recent_motor_unit_counts,clock.span)
                motor.complete(block)
            self._verify_backend_settings(backend)
            backend.check_run(self.seed,self.dt_ms,self.mode,self.membrane_solver,source_start,n_ticks)
            if (backend._tick != n_ticks or record_inputs and
                    (backend._observation_start != source_start or backend._source_start != source_start)):
                raise RuntimeError("observation boundaries differ from declared window")
            input_digest,clock_info=clock.receipt(n_ticks)
            delivery = schedule.receipt(backend)
            delivery["synthetic_opt_in"] = bool(synthetic_opt_in)
            times, gids = backend.spikes()
            events = backend.verified_events(times, gids)
            clock_info.update(native_run_verified=True, native_start_window_tick=source_start,
                              native_intervals_verified=True, native_events_verified=len(events),
                              native_port_bindings_verified=True, native_end_tick=backend._tick)
            motor_info=motor.receipt(events,backend.population_gids("MN"),self.exchange_ms)
            counts = dict(zip(backend.population_names,map(int,backend.population_counts)))
            if sum(counts.values()) != len(times):
                raise RuntimeError("population count differs from native event count")
            stats = backend.port_stats() if record_inputs else None
            metadata = observe_meta(stats,start_ms=observation_start_ms,stop_ms=duration_ms) if record_inputs else None
            if record_inputs:
                sources = backend.port_sources()
                metadata["source_split"] = verify_sources(backend,events,schedule,stats,sources,source_start)
            if wave_info is not None:
                if current_drive is not None:
                    delivered, excluded = verify_delivery(current_drive,backend,events,trace,wave_info)
                else:
                    delivered, excluded = verify_common_delivery(
                        common_synaptic_drive,backend,events,trace,wave_info)
            if multi_synaptic_packet is not None:
                multi_info = verify_multichannel_delivery(
                    multi_synaptic_packet, backend, events, multi_refractory, multi_charge
                )
            total = backend.terminal_dose()
            window = backend.terminal_dose(window=True)
            mechanistic_conductance_delivery = None
            if conductance_packet is not None:
                mechanistic_conductance_delivery = {
                    **conductance_packet.receipt(),
                    "calls": conductance_calls,
                    "all_ticks_delivered": conductance_calls * clock.span == n_ticks,
                    "backend_call_verified": True,
                }
                if mechanism_orchestration is not None:
                    mechanistic_conductance_delivery["orchestration"] = mechanism_orchestration
            diagnostics = projection.check(backend,events,source_start,n_ticks,total,window)
            receipt = RunReceipt(port_observation=metadata,waveform_drive=wave_info,
                model_id=self.manifest.model_id,condition=condition.name,seed=self.seed,
                duration_ms=float(duration_ms), manifest_total_cells=self.manifest.total_cells,
                dynamic_backend_cells=len(backend.cells),dynamic_backend_edges=len(backend.edges),
                dynamic_backend_pathways=len(backend.pathways),
                registered_backend_edges=backend.verified_graph["registered_pairs"],backend_status="canonical",
                disease_profile=condition.disease_profile,
                disease_status=("healthy_reference" if not disease else
                                "profiled_hypothesis" if hypothesis else "unparameterized_neutral"),
                tus_route=route,tus_gain_nS_per_pa=float(tus_gain_nS_per_pa),n_spikes=len(times),
                terminal_dose=total,behavior=behavior,
                terminal_window=window,terminal_projection=diagnostics,
                terminal_window_ms=[float(observation_start_ms),float(duration_ms)],
                numerics=backend.numerical_status(),
                tus_active_blocks=delivery["active_blocks"],tus_active_time_fraction=delivery["active_time_fraction"],
                tus_active_fraction=delivery["active_time_fraction"],tus_effective_blocks=delivery["effective_blocks"],
                tus_signed_current_pa={key: float(value) for key, value in signed_current.items()},
                tus_current_evidence_label=tus_current_evidence_label,
                tus_signed_current_delivery={
                    "schema": "signed-population-current-gate/1",
                    "neural_steps": n_ticks if current_gids else 0,
                    "active_steps": current_active_steps,
                    "active_step_fraction": (current_active_steps / n_ticks if current_gids else 0.0),
                    "envelope_fraction_sum": current_envelope_sum,
                    "charge_pA_ms": current_charge,
                    "left_edge_overlap_exact": True,
                    "units": "inward-positive pA and pA ms",
                },
                evidence_label=("engineering" if not disease else
                                "hypothesis" if hypothesis else "engineering_unparameterized_disease"),
                graph=backend.verified_graph,spike_sha256=sha256(events.tobytes()).hexdigest(),
                dt_ms=self.dt_ms,exchange_ms=self.exchange_ms,mode=self.mode,exposure_delivery=delivery,
                population_spike_counts=counts,overrides=dict(pathways=overrides,intrinsic=intrinsic,
                    profile_name=profile.name if profile else None, source=self._profile_source if profile else None),
                external_input_sha256=input_digest,command_clock=clock_info,motor_output=motor_info,
                tus_acoustic_provenance=acoustic_provenance,
                mechanistic_conductance_delivery=mechanistic_conductance_delivery,
                multichannel_synaptic_delivery=multi_info)
            raw = dict(spike_count=len(times),duration_ms=float(duration_ms),n_cells=len(backend.cells),
                       spike_times=times,spike_ids=gids,population_gids={
                           name:backend.population_gids(name) for name in backend.population_names},
                       active_tus_blocks=receipt.tus_active_blocks,active_tus_fraction=receipt.tus_active_fraction,
                       effective_tus_blocks=receipt.tus_effective_blocks,receipt=asdict(receipt))
            if stats is not None:
                raw["port_stats"]=stats
                raw["port_sources"]=sources
            if wave_info is not None:
                raw["native_waveform_pA"]=delivered
                raw["waveform_refractory_mask"]=excluded
            if component_traces is not None:
                raw["native_synaptic_components_pA"]=component_traces
            if multi_synaptic_packet is not None:
                raw["native_multichannel_epsc_inward_pA"] = multi_synaptic_packet.epsc_inward_pA.copy()
                raw["native_multichannel_ipsc_inward_pA"] = multi_synaptic_packet.ipsc_inward_pA.copy()
                raw["native_multichannel_refractory"] = multi_refractory.copy()
                raw["native_multichannel_charge_pA_ms"] = multi_charge.copy()
            if record_motor:
                raw["motor_units"]=motor.rows
                raw["motor_pools"]=motor.rows.sum(axis=-1)
        finally:
            backend.close()
        if output is not None:
            encoded = json.dumps(asdict(receipt),indent=2,ensure_ascii=False,allow_nan=False)
            with Path(output).open("x", encoding="utf-8") as handle:
                handle.write(encoded+"\n")
        return receipt,raw
