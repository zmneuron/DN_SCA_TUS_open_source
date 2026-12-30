"""Cross-check each exchange packet against the requested run, not only its peers."""
from collections.abc import Mapping
from dataclasses import asdict, fields
from hashlib import sha256

import numpy as np

from .behavior import BehaviorMetrics
from .disease import UNSPECIFIED
from .ports import observe_meta
from .readout_checks import roster
from .runner import RunReceipt
from .source_ports import RAW_PORTS, SOURCES
from .spec import finite, read_contract


def _require(actual, **wanted):
    if not isinstance(actual,Mapping):
        raise ValueError("missing exchange metadata")
    for key,expected in wanted.items():
        got = actual.get(key)
        if type(expected) is float:
            same = finite(got) and got == expected
        else:
            same = type(got) is type(expected) and got == expected
        if not same or key not in actual:
            raise ValueError(f"exchange metadata differs from request or packets: {key}")


def _array(values, shape):
    if (type(values) is not np.ndarray or values.shape != shape
            or values.dtype != np.float64 or not np.isfinite(values).all() or np.any(values<0)):
        raise ValueError("invalid returned observation array")
    return sha256(values.astype("<f8",copy=False).tobytes()).hexdigest()


def _ports(raw, meta, start, stop, start_ms, duration_ms):
    n = raw["n_cells"]
    stats, data = raw.get("port_stats"), raw.get("port_sources")
    _array(stats,(n,3,7))
    if not isinstance(data,Mapping) or set(data)!={"arrivals","delivered"}:
        raise ValueError("incomplete source export")
    raw_events, by_source = data["arrivals"], data["delivered"]
    arrival_signature = _array(raw_events,(2,n,4,2))
    delivered_signature = _array(by_source,(3,n,3,7))
    _require(meta, **observe_meta(stats,start_ms=start_ms,stop_ms=duration_ms))
    _require(meta.get("source_split"), schema="native-source-observation/1",
             native_window_verified=True, graph_contacts_verified_from_spikes=True,
             synthetic_gate_history_checked=True, physiological_event_rate=False,
             biological_validation=False, delivered_sources=SOURCES, arrival_sources=SOURCES[:2],
             arrival_ports=RAW_PORTS, arrival_columns=("positive_count","sum_peaks_nS"),
             start_tick=start,stop_tick=stop, arrivals_sha256=arrival_signature,
             delivered_sha256=delivered_signature, aggregated_bins=int(stats[:,:,0].sum()),
             graph_bins=int(by_source[0,:,:,0].sum()), injection_bins=int(by_source[1,:,:,0].sum()),
             surrogate_bins=int(by_source[2,:,:,0].sum()),
             graph_positive_contacts=int(raw_events[0,:,:,0].sum()),
             injected_positive_calls=int(raw_events[1,:,:,0].sum()),
             vl_latin="included_in_fast_ex", current_command_excluded=True)


def _native(r, manifest, state, dose, start, stop, dt, exchange):
    if set(r) != {f.name for f in fields(RunReceipt)}:
        raise ValueError("incomplete or incompatible native run receipt")
    total = sum(p.edge_count for p in manifest.pathways)
    core = manifest.registered_core_edges
    hypothesis = bool(state.pathway_overrides or state.intrinsic_overrides)
    _require(r,model_id=manifest.model_id,mode="MP",backend_status="canonical",
             dynamic_backend_edges=total,registered_backend_edges=core,
             dynamic_backend_pathways=len(manifest.pathways),terminal_window=dose,
             disease_profile=UNSPECIFIED,biological_validation=False,animal_count=0,
             disease_status="profiled_hypothesis" if hypothesis else "unparameterized_neutral",
             evidence_label="hypothesis" if hypothesis else "engineering_unparameterized_disease")
    _require(r["behavior"],**asdict(BehaviorMetrics()))
    _require(r["graph"],verified=True,structure_seed=manifest.seed,registered_pairs=core,
             engineered_pairs=total-core,manifest_scaffold_sha256=manifest.scaffold_sha256,
             topology_sha256=read_contract()["default_graph_sha256"])
    # Signed population currents require a per-neural-step clock even when
    # the external motor command is the constant-zero source.  Ordinary runs
    # retain the exchange-held zero-command contract.
    # Explicit per-neural-step packets bypass the exchange-held zero-command
    # clock.  Multi-channel EPSC/IPSC and continuous conductance transport use
    # the same clock contract as signed population current, even when their
    # numerical values happen to be zero.
    packet_clock = bool(r["tus_signed_current_pa"]
                        or r.get("multichannel_synaptic_delivery") is not None
                        or r.get("mechanistic_conductance_delivery") is not None)
    expected_held_steps = 1 if packet_clock else round(exchange / dt)
    _require(r["command_clock"],native_run_verified=True,native_intervals_verified=True,
             native_port_bindings_verified=True,native_start_window_tick=start,
             native_end_tick=stop,native_events_verified=r["n_spikes"],dt_ms=float(dt),
             ticks=stop,held_steps=expected_held_steps,sampling="constant_zero",
             provider_calls=0,generated_feedback=False)


def verify_state(raw,dose,state,manifest,groups,*,seed,dt_ms,exchange_ms,start_ms,duration_ms,
                 start,stop,membrane_solver,record_inputs):
    """Bind declared metadata and GIDs. Actual events are checked before windowing.

    A packet with only minimal event metadata carries no evidence of a native
    run. Once any native metadata are supplied the full contract is required.
    """
    n = manifest.total_cells
    _require(raw,n_cells=n,duration_ms=float(duration_ms))
    r = raw.get("receipt")
    _require(r,seed=int(seed),dt_ms=float(dt_ms),exchange_ms=float(exchange_ms),
             duration_ms=float(duration_ms),manifest_total_cells=n,dynamic_backend_cells=n,
             terminal_window_ms=[float(start_ms),float(duration_ms)])
    _require(r.get("numerics"),dt_ms=float(dt_ms),membrane_solver=membrane_solver)
    if not {"n_spikes","spike_sha256","population_spike_counts"}.issubset(r):
        raise ValueError("missing full-raster declaration")
    # Even a partial external packet may not assert animal or biological
    # validation evidence.  Do this before deciding whether the packet is a
    # native receipt, so omitted native fields cannot bypass the boundary.
    if "biological_validation" in r and (type(r["biological_validation"]) is not bool
                                         or r["biological_validation"] is not False):
        raise ValueError("biological validation cannot be asserted by an engineering packet")
    if "animal_count" in r and (type(r["animal_count"]) is not int or r["animal_count"] != 0):
        raise ValueError("animal count must remain zero for an engineering packet")
    observed = roster(raw)
    if set(observed)!=set(groups) or any(not np.array_equal(observed[k],v) for k,v in groups.items()):
        raise ValueError(f"{state.name} GID blocks differ from the registered scaffold")
    native = not {"model_id","backend_status","command_clock","mode","port_observation",
                  "terminal_projection","behavior","motor_output"}.isdisjoint(r)
    if native:
        _native(r,manifest,state,dose,start,stop,dt_ms,exchange_ms)
    if record_inputs:
        _ports(raw,r.get("port_observation"),start,stop,start_ms,duration_ms)
    elif r.get("port_observation") is not None or "port_stats" in raw or "port_sources" in raw:
        raise ValueError("unexpected port recording")
    return native
