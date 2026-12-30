"""Provenance and axis isolation of engineering exchanges, without animal pairing."""
from dataclasses import asdict
import hashlib
import math
import numpy as np

from .replay import CurrentDrive
from .synaptic_replay import CommonSynapticDrive, MultiChannelSynapticPlan
from .spec import digest


def _declaration(drive):
    if drive is None:
        return None
    if not isinstance(drive, (CurrentDrive, CommonSynapticDrive, MultiChannelSynapticPlan)):
        raise ValueError("a single verified replay or paired synaptic drive is required")
    return drive.declaration()


def _state_drive(state):
    drives = (state.current_drive, state.common_synaptic_drive, state.multi_synaptic_plan)
    if sum(value is not None for value in drives) > 1:
        raise ValueError("a state cannot declare more than one current or synaptic replay")
    return next((value for value in drives if value is not None), None)


def declare(mode, d, u):
    """Lock origins before simulation. Neither clock matching nor a shared group is a pair."""
    if mode not in ("engineering", "same_replay", "isolated_synthetic_exposure"):
        raise ValueError("only engineering exchange modes are available")
    left, right = _declaration(_state_drive(d)), _declaration(_state_drive(u))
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
    if declaration.get("drive_kind") == "common_synaptic_axis":
        if (info.get("drive_kind") != "common_synaptic_axis"
                or info.get("native_drive_verified") is not True
                or info.get("refractory_raster_verified") is not True
                or info.get("command_sha256") != info.get("native_waveform_sha256")):
            raise ValueError("paired current delivery differs from frozen components")
        return {
            **info["axis"],
            "population": info["population"],
            "local_id": info["local_id"],
            "gid": info["gid"],
            "onset_ms": info["onset_ms"],
            "command_sha256": info["command_sha256"],
            "epsc_command_sha256": info["epsc_command_sha256"],
            "ipsc_command_sha256": info["ipsc_command_sha256"],
            "source_ticks": info["source_ticks"],
            "scheduled_ticks": info["scheduled_ticks"],
            "pending_ticks": info["pending_ticks"],
            "charge_pA_ms": (info["axis"]["epsc_charge_pA_ms"]
                              + info["axis"]["ipsc_charge_pA_ms"]),
            "duration_ms": info["axis"]["duration_ms"],
        }
    # Exclude the measured refractory partition. It is downstream of the intrinsic axis.
    command = {key:info[key] for key in (
        "population", "local_id", "gid", "registry_sha256", "sample_id", "identity_sidecar", "onset_ms", "delay_ticks",
        "sign", "command_sha256", "source_ticks", "scheduled_ticks", "pending_ticks",
        "pending_outward_pA_ms", "scheduled_inward_pA_ms", "scheduled_absolute_pA_ms")}
    return {**info["recording"], **command}


def _actual_multichannel(info, declaration):
    """Return only the input-command identity for a native multi-channel run.

    Charge and refractory fields are deliberately excluded because they depend
    on the intrinsic membrane axis.  The per-GID waveform hashes and common
    clock remain part of the input-axis contract.
    """
    if info is None or declaration is None:
        raise ValueError("missing native multi-channel delivery")
    if (info.get("schema") != "native-multi-channel-synaptic-waveform/1"
            or info.get("delivery_status") != "verified_native_engineering_transport"
            or info.get("native_backend_call_verified") is not True):
        raise ValueError("native multi-channel delivery was not verified")
    actual = info.get("declaration")
    if not isinstance(actual, dict):
        raise ValueError("native multi-channel declaration is missing")
    # The expanded declaration adds runtime-resolved GIDs and array hashes.
    # Compare the immutable plan fields only, while retaining resolved hashes
    # in the returned command identity.
    immutable = ("schema", "population", "target_local_ids", "channel_count",
                 "clock", "evidence_label", "channels", "native_backend_required",
                 "biological_validation", "animal_count")
    for key in immutable:
        if actual.get(key) != declaration.get(key):
            raise ValueError("native multi-channel declaration differs from plan")
    return {
        "drive_kind": "multi_channel_synaptic_plan",
        "schema": info["schema"],
        "population": actual["population"],
        "target_local_ids": list(actual["target_local_ids"]),
        "resolved_local_ids": list(actual.get("resolved_local_ids", [])),
        "resolved_gids": list(actual.get("resolved_gids", [])),
        "channel_count": int(actual["channel_count"]),
        "clock": dict(actual["clock"]),
        "evidence_label": actual["evidence_label"],
        "channels": list(actual["channels"]),
        "epsc_inward_array_sha256": info["epsc_inward_array_sha256"],
        "ipsc_inward_array_sha256": info["ipsc_inward_array_sha256"],
        "target_gid_sha256": info["target_gid_sha256"],
    }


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
                or r["tus_signed_current_pa"] != {
                    key: float(value) for key, value in state.tus_signed_current_pa.items()
                }
                or r["tus_current_evidence_label"] != state.tus_current_evidence_label
                or r["tus_acoustic_provenance"] != (
                    None if state.tus_acoustic_calibration is None
                    else asdict(state.tus_acoustic_calibration)
                )
                or gate["exposure"] != (None if state.exposure is None else asdict(state.exposure))
                or r["overrides"]["pathways"] != state.pathway_overrides
                or r["overrides"]["intrinsic"] != state.intrinsic_overrides):
            raise ValueError("state declaration changed during exchange")
        drive = _state_drive(state)
        if isinstance(drive, MultiChannelSynapticPlan):
            if r.get("waveform_drive") is not None:
                raise ValueError("multi-channel state unexpectedly emitted a single waveform")
            cmd = _actual_multichannel(r.get("multichannel_synaptic_delivery"), declarations[arm])
        else:
            if r.get("multichannel_synaptic_delivery") is not None:
                raise ValueError("single-channel state unexpectedly emitted multi-channel delivery")
            cmd = _actual(r["waveform_drive"], declarations[arm])
        integrated = gate["integrated_peak_sum_nS_per_cell"]
        if (not math.isfinite(integrated) or integrated < 0 or (route == "sham" and integrated)
                or not math.isclose(integrated + gate["pending_peak_nS_per_cell"],
                                    gate["scheduled_peak_sum_nS_per_cell"], rel_tol=1e-14,abs_tol=0)):
            raise ValueError("invalid scheduled versus consumed peak balance")
        signature = dict(current=cmd, exposure=gate,
                         signed_current=r["tus_signed_current_pa"],
                         signed_current_label=r["tus_current_evidence_label"],
                         acoustic_provenance=r["tus_acoustic_provenance"],
                         signed_current_delivery=r["tus_signed_current_delivery"],
                         external_input_sha256=r["external_input_sha256"],
                         effective_synapses_sha256=r["graph"]["effective_synapses_sha256"])
        if signature != signatures.setdefault(arm, signature):
            raise ValueError("the S input changed while only the M axis should change")
        commands[arm] = cmd
        mean_outward = None
        if cmd is not None and "charge_pA_ms" in cmd and "duration_ms" in cmd:
            mean_outward = cmd["charge_pA_ms"] / cmd["duration_ms"]
        arms[arm] = dict(source=cmd, route=route, gate_status=gate["status"],
            integrated_peak_sum_nS_per_cell=integrated, signature_sha256=digest(signature),
            mean_outward_pA=mean_outward)
    # The command digest is an input-axis contract.  DD and DU share the
    # disease-side input S_D, while UD and UU share the TUS-side input S_U.
    # They can legitimately have different digests when one axis uses a
    # signed population current.  Requiring one digest across all four states
    # would therefore conflate an input-axis change with the intrinsic-axis
    # exchange and would reject a valid four-state design.
    for left, right in (("DD", "DU"), ("UD", "UU")):
        if receipts[left]["external_input_sha256"] != receipts[right]["external_input_sha256"]:
            raise ValueError(f"external command drift within {left[0]} input axis")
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
