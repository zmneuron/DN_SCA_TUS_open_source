"""Provenance and axis isolation of engineering exchanges, without animal pairing."""
from dataclasses import asdict
import hashlib
import math
import numpy as np

from .replay import CurrentDrive
from .spec import digest


def _declaration(drive):
    if drive is None:
        return None
    if not isinstance(drive, CurrentDrive):
        raise ValueError("a single verified replay is required")
    return dict(population=drive.population, local_id=int(drive.local_id), onset_ms=float(drive.onset_ms),
                registry_sha256=None if drive.registry is None else drive.registry.sha256,
                sample_id=drive.sample_id, recording=drive.replay.receipt())


def declare(mode, d, u):
    """Lock origins before simulation. Neither clock matching nor a shared group is a pair."""
    if mode not in ("engineering", "same_replay", "isolated_synthetic_exposure"):
        raise ValueError("only engineering exchange modes are available")
    left, right = _declaration(d.current_drive), _declaration(u.current_drive)
    if mode == "same_replay" and (left is None or left != right):
        raise ValueError("one identical recording, window and target required")
    if mode == "isolated_synthetic_exposure" and (
            left != right or d.pathway_overrides != u.pathway_overrides
            or d.tus_route != "sham" or u.tus_route == "sham"
            or u.exposure is None or not u.tus_gain_nS_per_pa):
        raise ValueError("isolate an active synthetic drive against sham, with other inputs fixed")
    return {"D": left, "U": right}


def _actual(info, declaration):
    if info is None:
        if declaration is not None:
            raise ValueError("missing current")
        return None
    if (declaration is None or any(info[key] != v for key,v in declaration.items())
            or info["native_drive_verified"] is not True or info["refractory_raster_verified"] is not True
            or info["command_sha256"] != info["native_waveform_sha256"]):
        raise ValueError("current delivery differs from frozen recording or command")
    # Exclude the measured refractory partition. It is downstream of the intrinsic axis.
    command = {key:info[key] for key in (
        "population", "local_id", "gid", "registry_sha256", "sample_id", "onset_ms", "delay_ticks",
        "sign", "command_sha256", "source_ticks", "scheduled_ticks", "pending_ticks",
        "pending_outward_pA_ms", "scheduled_inward_pA_ms", "scheduled_absolute_pA_ms")}
    return {**info["recording"], **command}


def _check_raster(raw, row):
    grid = np.rint(raw["spike_times"] / row["dt_ms"])
    events = np.column_stack((grid, raw["spike_ids"])).astype("<i4")
    if (not np.array_equal(grid * row["dt_ms"], raw["spike_times"])
            or len(events) != row["n_spikes"] or hashlib.sha256(events).hexdigest() != row["spike_sha256"]):
        raise ValueError("spike raster differs from state receipt")


def compare(mode, states, declarations, receipts, raws):
    """Check the delivered S axis across M, and distinguish scheduled from consumed peaks."""
    arms, commands, signatures = {}, {}, {}
    for name, r in receipts.items():
        _check_raster(raws[name], r)
        state = states[name]
        arm = name[0]
        gate = r["exposure_delivery"]
        route = state.tus_route
        if (route != r["tus_route"] or route != gate["route"]
                or r["condition"] != ("D_sham" if route == "sham" else "D_TUS")
                or gate["gain_nS_per_pa"] != state.tus_gain_nS_per_pa
                or r["tus_gain_nS_per_pa"] != state.tus_gain_nS_per_pa
                or gate["exposure"] != (None if state.exposure is None else asdict(state.exposure))
                or r["overrides"]["pathways"] != state.pathway_overrides
                or r["overrides"]["intrinsic"] != state.intrinsic_overrides):
            raise ValueError("state declaration changed during exchange")
        cmd = _actual(r["waveform_drive"], declarations[arm])
        integrated = gate["integrated_peak_sum_nS_per_cell"]
        if (not math.isfinite(integrated) or integrated < 0 or (route == "sham" and integrated)
                or not math.isclose(integrated + gate["pending_peak_nS_per_cell"],
                                    gate["scheduled_peak_sum_nS_per_cell"], rel_tol=1e-14,abs_tol=0)):
            raise ValueError("invalid scheduled versus consumed peak balance")
        signature = dict(current=cmd, exposure=gate, external_input_sha256=r["external_input_sha256"],
                         effective_synapses_sha256=r["graph"]["effective_synapses_sha256"])
        if signature != signatures.setdefault(arm, signature):
            raise ValueError("the S input changed while only the M axis should change")
        commands[arm] = cmd
        arms[arm] = dict(source=cmd, route=route, gate_status=gate["status"],
            integrated_peak_sum_nS_per_cell=integrated, signature_sha256=digest(signature),
            mean_outward_pA=None if cmd is None else cmd["charge_pA_ms"]/cmd["duration_ms"])
    if len({r["external_input_sha256"] for r in receipts.values()}) != 1:
        raise ValueError("external command drift between states")
    for left, right in (("DD","UD"), ("DU","UU"), ("DD","DU"), ("UD","UU")):
        a, b = receipts[left], receipts[right]
        if (signatures[left[0]] == signatures[right[0]]
                and a["graph"]["effective_cells_sha256"] == b["graph"]["effective_cells_sha256"]
                and a["spike_sha256"] != b["spike_sha256"]):
            raise ValueError("identical inputs and intrinsic settings must reproduce the same events")
    d, u = commands["D"], commands["U"]
    differences = (["presence"] if (d is None) != (u is None) else
                   [] if d is None else sorted(k for k in d if d[k] != u[k]))
    same = d is not None and not differences
    path_changed = receipts["DD"]["graph"]["effective_synapses_sha256"] != (
        receipts["UD"]["graph"]["effective_synapses_sha256"])
    isolated = (not differences and not path_changed
                and states["DD"].pathway_overrides == states["UD"].pathway_overrides
                and arms["D"]["route"] == "sham" and arms["U"]["route"] != "sham"
                and arms["U"]["integrated_peak_sum_nS_per_cell"] > 0.)
    if mode == "isolated_synthetic_exposure" and not isolated:
        raise ValueError("no isolated synthetic drive consumed within the run")
    if mode == "same_replay" and not same:
        raise ValueError("different replay commands")
    return dict(schema="engineering-input-comparison/1", mode=mode, arms=arms,
                replay_differences=differences, identical_replay=same,
                both_sham=all(a["route"]=="sham" for a in arms.values()),
                effective_synapses_changed=path_changed, isolated_synthetic_exposure=isolated,
                pairing_scope="recording_reuse_only" if same else "none",
                paired_animals=False, treatment_inference=False, biological_validation=False)
