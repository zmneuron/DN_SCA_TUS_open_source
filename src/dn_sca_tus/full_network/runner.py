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
from .contract import validate_manifest, verify_backend
from .behavior import BehaviorMetrics
from .ports import observe_meta
from .source_ports import verify_sources
from .terminal import Projection
from .motor import CommandClock, MotorRecorder
from .replay import CurrentDrive, verify_delivery
from .disease import DiseaseProfile, resolve_hypothesis
from .conditions import assert_same_scaffold, make_condition_run
from .spec import FullNetworkManifest
from .tus import AcousticExposure, ExposureSchedule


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
        tus_event_step_ms: float | None = None,
        input_provider: Callable[[float], tuple[np.ndarray, float, np.ndarray, np.ndarray]] | None = None,
        input_sampling: str = "neural_step",
        record_motor: bool = False,
        behavior_events: Sequence[Mapping[str, object]] = (),
        tus_route_override: str | None = None,
        output: str | Path | None = None,
        current_drive: CurrentDrive | None = None,
        record_inputs: bool = False,
        observation_start_ms: float = 0.,
    ) -> tuple[RunReceipt, dict]:
        """Run one verified condition with raw events available for independent replay.

        Changing external commands are sampled at neural left edges. Pass
        input_sampling="exchange_hold" only for sources intentionally held for
        a whole exchange block. No command samples imply no body coupling.
        The optional synthetic event bin fixes physical input times across
        neural grids. Its width must divide one exchange block exactly.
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
        schedule = ExposureSchedule(routes[route], exposure, tus_gain_nS_per_pa, self.dt_ms,
                                    self.ticks_per_block, n_blocks, verify_native=True,
                                    event_step_ms=tus_event_step_ms)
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
        clock = CommandClock(input_provider,input_sampling,self.ticks_per_block,self.dt_ms)
        motor = MotorRecorder(n_blocks,self.ticks_per_block,record_motor)
        backend = self._backend(overrides, intrinsic)
        try:
            self._verify_backend_settings(backend)
            projection = Projection.capture(backend)
            wave_info=None
            if record_inputs:
                backend.track_port_sources(source_start)
            if current_drive is not None:
                if not isinstance(current_drive,CurrentDrive):
                    raise ValueError("only a single validated CurrentDrive is accepted")
                gid,trace,wave_info=current_drive.plan(backend,condition.name,duration_ms)
                backend.observe_waveform(gid,len(trace))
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
                    wave=None if current_drive is None else (gid,trace[offset:offset+clock.span])
                    pools=backend.advance(*args,step_current_pA=wave,neural_steps=clock.span)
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
                delivered, excluded = verify_delivery(current_drive,backend,events,trace,wave_info)
            total = backend.terminal_dose()
            window = backend.terminal_dose(window=True)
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
                evidence_label=("engineering" if not disease else
                                "hypothesis" if hypothesis else "engineering_unparameterized_disease"),
                graph=backend.verified_graph,spike_sha256=sha256(events.tobytes()).hexdigest(),
                dt_ms=self.dt_ms,exchange_ms=self.exchange_ms,mode=self.mode,exposure_delivery=delivery,
                population_spike_counts=counts,overrides=dict(pathways=overrides,intrinsic=intrinsic,
                    profile_name=profile.name if profile else None, source=self._profile_source if profile else None),
                external_input_sha256=input_digest,command_clock=clock_info,motor_output=motor_info)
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
