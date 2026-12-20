"""Independent reconstruction of the native cell and limb tables before integration."""
from __future__ import annotations

from hashlib import sha256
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
    _require(bool(net._ctx) and len(net._native_buffers)==len(layout),"native storage unavailable")
    for (name,(dtype,shape)), original,pointer in zip(layout.items(),net._native_buffers,net._native_addresses):
        value = getattr(net,name)
        _require(original is value and value.ctypes.data == pointer and value.dtype == dtype
                 and value.shape == shape and value.flags.c_contiguous and value.flags.aligned,
                 f"{name} no longer matches the native buffer")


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
