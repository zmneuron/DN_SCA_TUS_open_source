"""Independent reconstruction of the native cell and limb tables before integration."""
from __future__ import annotations

from hashlib import sha256
import math
import numpy as np

from .spec import finite

_LIMBS = ("LF","RF","LH","RH")
_MUSCLES = ("protract","retract","flex","extend")
_SHEAR = ("shear_plus","shear_minus")
_COLUMNS = ("C_pF","gL_nS","EL_mV","Vth_mV","Vreset_mV","refractory_ms","bias_pA",
            "tau_ex_ms","tau_in_ms","tau_mf_slow_ms","init_mV","oscillator_gain_pA","phase_offset_rad")


def _require(ok, message):
    if not ok:
        raise ValueError("network contract: " + message)


def _buffers(m, net):
    n, k = m.total_cells, len(m.pathways)
    layout = {
        "_ip":(np.int32,(n,4)), "_fp":(np.float64,(n,13)),
        "_offset":(np.int32,(n+1,)), "_edge4":(np.int32,(sum(p.edge_count for p in m.pathways),4)),
        "_paths":(np.float64,(k,5)), "population_counts":(np.int64,(len(m.populations),)),
        "_input":(np.float64,(28,)), "_motor":(np.float64,(4,4)), "_units":(np.float64,(4,4,8)),
    }
    _require(bool(net._ctx) and len(net._native_buffers)==len(layout)==len(net._native_addresses),
             "native storage unavailable")
    for (name,(dtype,shape)), original,pointer in zip(layout.items(),net._native_buffers,net._native_addresses):
        value = getattr(net,name)
        _require(original is value and value.ctypes.data == pointer and value.dtype == dtype
                 and value.shape == shape and value.flags.c_contiguous and value.flags.aligned,
                 f"{name} no longer matches the native buffer")


def _escape_initial(n, seed, io_gids):
    """First SplitMix64 innovation in scalar Python integer arithmetic."""
    rng = np.zeros(n, dtype=np.uint64)
    threshold = np.zeros(n, dtype=np.float64)
    mask = 2**64 - 1
    for gid in map(int, io_gids):
        initial = seed ^ (0xD1B54A32D192ED03 * (gid + 1) & mask)
        value = (initial + 0x9E3779B97F4A7C15) & mask
        rng[gid] = value
        value = ((value ^ (value >> 30)) * 0xBF58476D1CE4E5B9) & mask
        value = ((value ^ (value >> 27)) * 0x94D049BB133111EB) & mask
        value ^= value >> 31
        threshold[gid] = -math.log(((value >> 12) + .5) / 2**52)
    return rng, threshold


def verify_initial(manifest, net, par):
    """Read back the borrowed pointers and the native copies made at construction."""
    n = manifest.total_cells
    _require(net._tick == 0 and not net._wave_charge.any() and net._observation is None,
             "unexpected native or observer history")
    steps = round(net.exchange_ms / net.dt_ms)
    slots = max(int(net.edges[:, 3].max()) + 2, steps + 1)
    _require(net._nslots == slots and net._nstep == steps, "native queue or exchange interval")
    pointers = np.array(net._native_addresses, dtype=np.uintp)
    vl = net.population_gids("VL_R")
    io = par["io_escape"]
    controls = np.array([net.dt_ms, par["stance_fraction"], par["swing_burst"],
                         math.exp(-net.dt_ms / par["slow_rate_tau_ms"]),
                         io["lambda0_per_ms"], io["tau_voltage_mV"], vl[0], vl[-1]+1],
                        dtype=np.float64)
    def alpha_terms(dt):
        ratios = dt / net._fp[:, 7:10]
        decay = np.empty((n, 6))
        decay[:, ::2] = np.fromiter((math.exp(-x) for x in ratios.flat), float).reshape(n, 3)
        decay[:, 1::2] = decay[:, ::2] * ratios
        return decay
    decay = alpha_terms(net.dt_ms)
    half = alpha_terms(.5 * net.dt_ms) if net.membrane_solver == "exponential_midpoint" else None
    rng, threshold = _escape_initial(n, net.seed, net.population_gids("IO_L"))
    rate = np.zeros(n)
    indices = [i for i, p in enumerate(manifest.pathways) if p.port == "LATIN"]
    targets, pids = net.edges[np.isin(net.edges[:, 2], indices), 1:3].T
    np.add.at(rate, targets, net._paths[pids, 0] * par["rate_filter_initial_Hz"] / 1000.)
    tables = (pointers, controls, decay, rate, rng, threshold)
    code = net._lib.neural_check_initial(net._ctx, n, len(manifest.pathways), slots,
                                          *(a.ctypes.data for a in tables),
                                          None if half is None else half.ctypes.data)
    messages = ("ok", "clock or dimensions", "borrowed addresses", "global settings",
                "counter history", "initial voltage or conductance", "conductance decay",
                "rate prehistory", "IO stream", "release history", "nonempty event queue")
    _require(code == 0, f"native initial state differs ({messages[code]})")
    losses = np.fromiter((-math.expm1(-z) for z in (net.dt_ms/net._fp[:,7:10]).flat),float)
    rate_loss = -math.expm1(-net.dt_ms / par["slow_rate_tau_ms"])
    guard = np.zeros(n)
    w = net._paths[pids,0]
    low = w < 2.**-480
    np.add.at(guard,targets[low],np.ldexp(w[low],256)*par["rate_filter_initial_Hz"]/1000.)
    _require(net._lib.neural_check_loss(net._ctx,n,rate_loss,losses.ctypes.data,guard.ctypes.data),
             "native decay losses or guarded histories changed")
    return dict(native_initial_state_verified=True, native_decay_terms=int(decay.size),
                native_loss_terms=int(losses.size),native_rate_loss=rate_loss,
                native_low_histories_verified=True,
                native_midpoint_terms=0 if half is None else int(half.size),
                native_rate_history_verified=True, native_escape_streams=int(np.count_nonzero(threshold)),
                native_settings_sha256=sha256(controls.astype("<f8").tobytes()).hexdigest())


def _limb_indices(name,n):
    """Compute the native pool identities directly from the frozen GID partition."""
    if name == "MF_L":
        return np.zeros(n,dtype=int),np.arange(n)%4
    if name in {"Ia","MN","SpIN","Skin"}:
        channels = 2 if name=="Skin" else 4
        _require(n%(4*channels)==0 and (name!="MN" or n==128), f"{name} pool dimensions")
        width = n//(4*channels)
        return np.repeat(np.arange(4),n//4), np.tile(np.repeat(np.arange(channels),width),4)
    return np.full(n,-1),np.full(n,-1)


def verify_cells(manifest, net, par, intrinsic_overrides):
    """Check the instantiated table, including the two distinct sources of heterogeneity."""
    _buffers(manifest,net)
    _require(tuple(par["membrane_columns"]) == ("count",*_COLUMNS[:10],"oscillator_gain_pA"),
             "parameter column order")
    _require(not set(intrinsic_overrides)-manifest.population_counts.keys(),"unknown intrinsic override")
    gen = np.random.Generator(np.random.PCG64(np.random.SeedSequence(net.seed, spawn_key=(0,))))
    offset = 0
    for pop in manifest.populations:
        name = pop.name
        n = pop.count
        section = slice(offset,offset+n)
        limb, pool = _limb_indices(name,n)
        _require(np.array_equal(net._ip[section,1],limb) and np.array_equal(net._ip[section,2],pool),
                 f"{name} native limb or muscle address")
        names = _SHEAR if name=="Skin" else _MUSCLES
        for cell,l,j in zip(net.cells[section],limb,pool):
            _require(cell.get("limb")==(_LIMBS[l] if l>=0 else "")
                     and cell.get("muscle")== (names[j] if j>=0 else "")
                     and type(cell.get("candidate_Lat_to_VL")) is int
                     and cell["candidate_Lat_to_VL"] in (0,1), f"{name} exported limb, pool or projection flag")
        encoder = name in {"Ia","Skin"}
        cols = dict(zip(par["membrane_columns"],par["populations"][name],strict=True))
        _require(cols["count"]==n, f"{name} parameter count")
        changes = intrinsic_overrides.get(name,{})
        allowed = set(_COLUMNS[:-1])
        if name not in {"SpIN","MN","MF_L"}:
            allowed.remove("oscillator_gain_pA")
        if name != "Lat_E_L":
            allowed.remove("tau_mf_slow_ms")
        _require((not encoder or not changes) and set(changes)<=allowed
                 and all(finite(v) for v in changes.values()),f"{name} invalid declared override")
        cols.update(changes)
        # One matrix draw, independently of the native scalar loop. Initial-state
        # overrides still consume the random variate of the unmodified cell.
        draws = gen.random((n,3 if encoder else 2))
        spread = par["bias_relative_spread"]
        bias = cols["bias_pA"] * (1. + (2.*spread*draws[:,0] - spread))
        low = min(cols["Vreset_mV"],cols["EL_mV"])
        v0 = low+(cols["Vth_mV"]-low)*draws[:,1]
        if "init_mV" in changes:
            v0 = np.full(n,changes["init_mV"])
        if name=="MN":
            bias = cols["bias_pA"]+(3.5-np.arange(n)%8)*par["mn_rheobase_spread_pA"]/3.5
        if encoder:
            bias = par["afferent_encoder"][name]["baseline_Hz"]
            cols["oscillator_gain_pA"] = par["afferent_encoder"][name]["slope_Hz_per_normalized_unit"]
            v0 = draws[:,2]
        cols.update(bias_pA=bias,init_mV=v0,phase_offset_rad=par["phase_offset_rad"])
        expected = np.column_stack([np.broadcast_to(cols[key],(n,)) for key in _COLUMNS])
        differ = np.argwhere(net._fp[section] != expected)
        if differ.size:
            loc,k=differ[0]
            raise ValueError(f"network contract: {name} local {loc} field {_COLUMNS[k]} differs from declaration")
        offset += n
    return {"verified_cell_fields":int(net._fp.size),
            "verified_native_buffers":len(net._native_buffers),
            "native_cell_index_sha256":sha256(net._ip.astype("<i4").tobytes()).hexdigest()}
