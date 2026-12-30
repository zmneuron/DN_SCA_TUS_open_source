"""Addressable conductance spiking network coupled to the four-limb plant (ms, mV, pA, nS)."""
import csv
import ctypes as ct
from functools import lru_cache
import gzip
import hashlib
import json
import math
from numbers import Integral, Real
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
POPULATIONS = ("MF_L","Granule_L","Golgi_L","Basket_L","Stellate_L","PC_L","Lat_E_L","Lat_I_local_L","Lat_I_NO_L","IO_L","IPN_L",
               "RF_BS","VL_R","TRN_R","CFA_L23E_R","CFA_L5ET_R","CFA_L6CT_R",
               "CFA_I_R","SpIN","MN","Ia","Skin")
PORTS = ("EX","IN","SLOW","LATIN")
LIMBS = ("LF","RF","LH","RH")
MUSCLES = ("protract","retract","flex","extend")
MODES = {"M0":0,"MR":1,"MP":2}
MEMBRANE_SOLVERS = ("euler", "exponential_midpoint")
INTRINSIC_FIELD_INDEX = {
    "C_pF": 0,
    "gL_nS": 1,
    "EL_mV": 2,
    "Vth_mV": 3,
    "Vreset_mV": 4,
    "refractory_ms": 5,
    "bias_pA": 6,
    "tau_ex_ms": 7,
    "tau_in_ms": 8,
    "tau_mf_slow_ms": 9,
    "init_mV": 10,
    "oscillator_gain_pA": 11,
}


@lru_cache(maxsize=1)
def _library():
    # Isolated build products allow concurrent jobs and do not modify user caches.
    src = HERE / "neural_kernel.c"
    with tempfile.TemporaryDirectory(prefix="mouse-neural-kernel-") as folder:
        so = Path(folder) / "neural.so"
        subprocess.run(["cc","-std=c99","-O3","-fPIC","-shared",str(src),"-lm","-o",str(so)],check=True)
        lib = ct.CDLL(str(so))
    ptr, integer, real = ct.c_void_p, ct.c_int, ct.c_double
    lib.neural_new.argtypes = [integer,integer,integer,real,real,real]+[ptr]*9
    lib.neural_new.restype = ptr
    lib.neural_advance.argtypes = [ptr,integer,integer,real,ptr,integer,ptr,ptr,ptr]
    lib.neural_advance_conductance.argtypes = [ptr,integer,integer,real,ptr,integer,ptr,ptr,ptr,ptr,ptr,ptr,ptr,ptr,ptr,ptr]
    lib.neural_advance_conductance.restype = integer
    lib.neural_advance_multi.argtypes = [ptr,integer,integer,real,ptr,integer,ptr,ptr,ptr,ptr,ptr,ptr]
    lib.neural_advance_multi.restype = integer
    lib.neural_check_multi_interval.argtypes = [ptr,integer,integer,integer,real,ptr,ptr,integer,integer,ptr,ptr,ptr,ptr,ptr,ptr,integer]
    lib.neural_check_multi_interval.restype = integer
    lib.neural_clear_multi.argtypes = [ptr]
    lib.neural_clear_multi.restype = None
    lib.neural_check_conductance_interval.argtypes = [ptr,integer,integer,integer,real,ptr,ptr,integer,integer,ptr,ptr,ptr,ptr,ptr,ptr,ptr,ptr,ptr,integer]
    lib.neural_check_conductance_interval.restype = integer
    lib.neural_clear_conductance.argtypes = [ptr]
    lib.neural_clear_conductance.restype = None
    lib.neural_check_initial.argtypes = [ptr,integer,integer,integer]+[ptr]*7
    lib.neural_check_loss.argtypes = [ptr,integer,real,ptr,ptr]
    lib.neural_check_loss.restype = integer
    lib.neural_check_interval.argtypes = [ptr,integer,integer,integer,real,ptr,ptr,integer,ptr,ptr,ptr,integer]
    lib.neural_check_run.argtypes = [ptr,ct.c_uint64,real,integer,integer,integer,integer]
    lib.neural_check_events.argtypes = [ptr,ct.c_size_t,ptr]
    lib.neural_set_membrane.argtypes = [ptr,integer]
    lib.neural_numerics.argtypes = [ptr,ptr]
    lib.neural_reset_window.argtypes = [ptr]
    lib.neural_reset_port_area.argtypes = [ptr]
    lib.neural_reset_port_area.restype = None
    lib.neural_window.argtypes = [ptr,ptr]
    lib.neural_watch_waveform.argtypes = [ptr,integer,integer,ptr,ptr]
    lib.neural_track_sources.argtypes = [ptr,integer]
    lib.neural_source_stats.argtypes = [ptr,integer,integer,integer,ptr,ptr]
    lib.neural_area_guards.argtypes = [ptr,integer,integer,integer,ptr,ptr]
    lib.neural_area_guards.restype = integer
    lib.neural_set_io_escape.argtypes = [ptr,ct.c_uint64,real,real]
    lib.neural_free.argtypes = [ptr]
    lib.neural_set_stance.argtypes = [ptr,real,integer]
    lib.neural_set_stance.restype = None
    lib.neural_inject.argtypes = [ptr,integer,integer,integer,real]
    lib.neural_inject.restype = integer
    lib.neural_injections.argtypes = [ptr]
    lib.neural_injections.restype = ct.c_uint64
    lib.neural_check_injection.argtypes = [ptr,ct.c_uint64,integer,integer,integer,real]
    lib.neural_nevents.argtypes = [ptr]
    lib.neural_nevents.restype = ct.c_size_t
    lib.neural_dose.argtypes = [ptr,ptr]
    lib.neural_events.argtypes = [ptr,ptr,ptr]
    lib.neural_state.argtypes = [ptr,integer,ptr]
    for name in ("neural_events", "neural_state", "neural_free", "neural_dose",
                 "neural_numerics", "neural_reset_window", "neural_window"):
        getattr(lib, name).restype = None
    return lib


def _finite(value):
    """Require a finite C double and preserve the distinction between zero and nonzero."""
    if not isinstance(value, Real) or isinstance(value, bool):
        return False
    try:
        v = float(value)
    except (OverflowError, ValueError, TypeError):
        return False
    return math.isfinite(v) and (v!=0. or bool(value==0))


def _check_observed(values):
    """Reject missing and boolean items before ndarray promotion drops that information."""
    if isinstance(values, np.ndarray):
        if values.dtype.kind not in "fiu" or (np.ma.isMaskedArray(values) and np.ma.is_masked(values)):
            raise ValueError("masked or non-numeric input")
        if values.dtype.kind=="f" and values.dtype.itemsize>8:
            with np.errstate(over="ignore",under="ignore",invalid="ignore"):
                rounded = values.astype(np.float64)
            if not np.isfinite(rounded).all() or np.any((values!=0)&(rounded==0)):
                raise ValueError("unrepresentable input in binary64")
    elif isinstance(values, (tuple, list, range)):
        for value in values:
            _check_observed(value)
    elif not _finite(values):
        raise ValueError("invalid external numeric value")


def _command(values, shape, *, lower=None):
    _check_observed(values)
    a=np.asarray(values)
    if (a.shape!=shape or a.dtype.kind not in "fiu" or not np.all(np.isfinite(a))
            or (lower is not None and (np.any(a<lower) or np.any(a>1.)))):
        raise ValueError("invalid external command shape, units or range")
    return a


def _integer(value, name, lower, stop):
    if isinstance(value, bool) or not isinstance(value, Integral) or not lower <= value < stop:
        raise ValueError(f"{name} must be an integer in [{lower},{stop})")
    return int(value)


def _ticks(ms, dt):
    if not _finite(ms) or ms <= 0 or not _finite(dt) or dt <= 0 or ms/dt >= 2**31:
        raise ValueError("invalid or unrepresentable time in ms")
    ticks = round(ms/dt)
    if ticks < 1 or not math.isclose(ms/dt, ticks, rel_tol=0, abs_tol=1e-8):
        raise ValueError(f"{ms} ms must be a positive integer multiple of {dt} ms")
    return ticks


class MonotonicityError(FloatingPointError):
    """A proposed explicit update would cross the frozen equilibrium."""

    def __init__(self, diagnostics):
        self.diagnostics = diagnostics
        super().__init__(f"Euler monotonicity failure at tick {diagnostics['peak_tick']}, "
                         f"GID {diagnostics['peak_gid']}, hG/C={diagnostics['max_hG_over_C']}")


class NeuralCircuit:
    """Fixed graph and causal synaptic state, common prehistory across switchable delivery modes."""
    population_names = POPULATIONS

    def __init__(self, seed=1, mode="MP", dt_ms=.1, exchange_ms=.5, overrides=None,
                 stance_fraction=None, swing_burst=None, intrinsic_overrides=None, structure_seed=20261219,
                 membrane_solver="euler"):
        self._lib = _library()
        self._ctx = None
        if membrane_solver not in MEMBRANE_SOLVERS:
            raise ValueError("unknown membrane solver")
        self._membrane_solver = membrane_solver
        self._solver_index = MEMBRANE_SOLVERS.index(membrane_solver)
        if not _finite(dt_ms) or not 0 < dt_ms <= .25:
            raise ValueError("neural dt_ms must be within (0,0.25]")
        self.dt_ms = float(dt_ms)
        self._nstep = _ticks(exchange_ms,self.dt_ms)
        self.exchange_ms = float(exchange_ms)
        self.mode = mode
        self._tick = 0
        self._observation = None
        self._source_start = None
        self._wave_charge = np.zeros(4, dtype=np.float64)
        self._wave_audit = None
        self.seed = _integer(seed, "seed", 0, 2**64)
        self.structure_seed = _integer(structure_seed, "structure_seed", 0, 2**64)
        par = json.loads((HERE/"neural_parameters.json").read_text(encoding="utf-8"))
        self.population_sizes = np.array([par["populations"][g][0] for g in POPULATIONS],dtype=int)
        self.starts = np.r_[0,np.cumsum(self.population_sizes)]
        self.cells = []
        self._lookup = {}
        ips, fps = [], []
        # Retain historical stream numbers. Seeds for cell dynamics no longer resample edges.
        initial_rng = np.random.default_rng(np.random.SeedSequence(self.seed, spawn_key=(0,)))
        structure_rng = np.random.default_rng(np.random.SeedSequence(self.structure_seed, spawn_key=(1,)))
        intrinsic_overrides = dict(intrinsic_overrides or {})
        unknown_intrinsic = set(intrinsic_overrides) - set(POPULATIONS)
        if unknown_intrinsic:
            raise ValueError(f"Unknown intrinsic override population: {sorted(unknown_intrinsic)}")
        for population, fields in intrinsic_overrides.items():
            if not isinstance(fields, dict):
                raise ValueError(f"Intrinsic overrides for {population} must be a mapping")
            unknown_fields = set(fields) - set(INTRINSIC_FIELD_INDEX)
            if unknown_fields:
                raise ValueError(f"Unknown intrinsic override field: {sorted(unknown_fields)}")
            if fields and population in ("Ia", "Skin"):
                raise ValueError("membrane overrides cannot be applied to a phase encoder")
            if "oscillator_gain_pA" in fields and population not in ("SpIN", "MN", "MF_L"):
                raise ValueError(f"no oscillator current at {population}")
            if "tau_mf_slow_ms" in fields and population != "Lat_E_L":
                raise ValueError(f"no slow conductance at {population}")
            if not all(_finite(value) for value in fields.values()):
                raise ValueError(f"Non-finite intrinsic override for {population}")
        lat_index = POPULATIONS.index("Lat_E_L")
        candidate = set(structure_rng.choice(self.population_sizes[lat_index],64,replace=False).tolist())
        for kind,g in enumerate(POPULATIONS):
            n,cap,gl,el,th,reset,ref,bias,tex,tin,tslow,gain=par["populations"][g]
            intrinsic = [cap, gl, el, th, reset, ref, bias, tex, tin, tslow, 0.0, gain]
            for field, value in intrinsic_overrides.get(g, {}).items():
                intrinsic[INTRINSIC_FIELD_INDEX[field]] = float(value)
            cap, gl, el, th, reset, ref, bias, tex, tin, tslow, init_override, gain = intrinsic
            if min(cap,gl,ref,tex,tin,tslow)<=0 or reset>=th or el>=th:
                raise ValueError(f"Invalid cell constants: {g}")
            if "init_mV" in intrinsic_overrides.get(g, {}) and not min(reset, el) <= init_override < th:
                raise ValueError(f"Invalid initial membrane potential override: {g}")
            if g not in ("Ia", "Skin"):
                _ticks(ref, self.dt_ms)
                for tau in (tex,tin,tslow):
                    for scale in ((1.,.5) if self._solver_index else (1.,)):
                        ratio = scale*self.dt_ms/tau
                        decay = math.exp(-ratio)
                        if not (sys.float_info.min <= decay < 1. and ratio*decay > 0.):
                            raise ValueError(f"unresolved alpha decay or rise at {g}")
            self._lookup[g]=np.arange(self.starts[kind],self.starts[kind+1])
            for loc in range(n):
                limb=muscle=-1
                if g in ("SpIN","MN","Ia"):
                    limb,muscle=divmod(loc//(n//16),4)
                elif g=="Skin":
                    limb,muscle=divmod(loc//(n//8),2)
                elif g=="MF_L":
                    limb,muscle=0,loc%4
                ibias=bias*(1+initial_rng.uniform(-par["bias_relative_spread"],par["bias_relative_spread"]))
                if g=="MN":
                    ibias=bias + (3.5-loc%8)*par["mn_rheobase_spread_pA"]/3.5
                # Always consume the same draw, including when this cell is clamped at t=0.
                init=initial_rng.uniform(min(reset,el),th)
                if "init_mV" in intrinsic_overrides.get(g, {}):
                    init=init_override
                driver=gain
                if g in ("Ia","Skin"):
                    spec=par["afferent_encoder"][g]
                    init=initial_rng.random();ibias=spec["baseline_Hz"];driver=spec["slope_Hz_per_normalized_unit"]
                gid=int(self.starts[kind]+loc)
                self.cells.append(dict(gid=gid,population=g,local_id=loc,
                    limb=LIMBS[limb] if limb>=0 else "",
                    muscle=(MUSCLES[muscle] if muscle>=0 and g!="Skin" else ("shear_plus","shear_minus")[muscle] if g=="Skin" else ""),
                    candidate_Lat_to_VL=int(g=="Lat_E_L" and loc in candidate)))
                ips.append([kind,limb,muscle,loc])
                fps.append([cap,gl,el,th,reset,ref,ibias,tex,tin,tslow,init,driver,par["phase_offset_rad"]])
        self._ip=np.asarray(ips,np.int32);self._fp=np.asarray(fps,np.float64)
        self.pathways=[]
        chunks=[]
        overrides=dict(overrides or {})
        allpaths={**par["scaffold_paths"],**par["new_paths"]}
        if set(overrides)-set(allpaths):
            raise ValueError("Unknown pathway override")
        with np.load(HERE/"scaffold_edges.npz",allow_pickle=False) as imported:
            for pid,(name,row) in enumerate(allpaths.items()):
                src,tgt=row[:2]
                source=self._lookup[src];target=self._lookup[tgt]
                if name in par["scaffold_paths"]:
                    key,port,delay,weight,U,rec,fac,x0=row[2:]
                    ij=imported[key];pre=source[ij[:,0]];post=target[ij[:,1]]
                    origin="registered_BSB_scaffold"
                else:
                    count,port,delay,weight,mapping=row[2:];U=rec=fac=0;x0=1
                    pre=[];post=[];origin="synthetic_fixed_indegree"
                    for j in target:
                        choices=source
                        if mapping=="candidate_projection":
                            choices=source[sorted(candidate)]
                        elif mapping=="LF":
                            choices=source[self._ip[source,1]==0]
                        elif mapping=="homonymous":
                            choices=source[(self._ip[source,1]==self._ip[j,1]) & (self._ip[source,2]==self._ip[j,2])]
                        elif mapping=="limb":
                            choices=source[self._ip[source,1]==self._ip[j,1]]
                        elif mapping=="left_flex":
                            if self._ip[j,1]!=0 or self._ip[j,2] not in (0,2):continue
                        elif mapping!="all":raise ValueError(f"Unknown mask {mapping}")
                        choices=choices[choices!=j]
                        pre.extend(structure_rng.choice(choices,count,replace=False));post.extend([j]*count)
                if not _finite(overrides.get(name,weight)) or not 0<=overrides.get(name,weight)<=100:
                    raise ValueError(f"Invalid projection weight {name}")
                if weight == 0 and overrides.get(name, weight) != 0:
                    raise ValueError("inactive addresses cannot be activated as chemical synapses")
                weight=float(overrides.get(name,weight))
                if not 0<=weight<=100 or not np.isfinite(weight) or rec<0 or fac<0 or not 0<=U<=1 or not 0<=x0<=1:
                    raise ValueError(f"Invalid projection parameters {name}")
                delay_ticks=_ticks(delay,self.dt_ms);pre,post=np.asarray(pre),np.asarray(post)
                length=len(pre)
                chunks.append(np.column_stack((pre,post,np.full(length,pid),
                             np.full(length,delay_ticks),np.full(length,PORTS.index(port)))))
                self.pathways.append(dict(path_id=pid,name=name,source=src,target=tgt,source_type=origin,
                                          receptor=port,delay_ms=delay,peak_nS=weight,U=U,tau_rec_ms=rec,
                                          tau_fac_ms=fac,initial_x=x0,initial_u=.5 if rec else 0,n_edges=length))
        edges=np.asarray(np.concatenate(chunks),np.int32)
        self.edges=edges[np.lexsort((edges[:,1],edges[:,2],edges[:,0]))]
        self._offset=np.asarray(np.r_[0,np.cumsum(np.bincount(self.edges[:,0],minlength=len(self.cells)))],np.int32)
        self._edge4=np.ascontiguousarray(self.edges[:,1:],np.int32)
        self._paths=np.array([[p[k] for k in ("peak_nS","U","tau_rec_ms","tau_fac_ms","initial_x")] for p in self.pathways])
        self._input=np.empty(28)
        self._motor=np.zeros((4,4))
        self._units=np.zeros((4,4,8))
        self.population_counts=np.zeros(len(POPULATIONS),np.int64)
        arrays=(self._ip,self._fp,self._offset,self._edge4,self._paths,self.population_counts,self._input,self._motor,self._units)
        # Keep all borrowed buffers alive for the lifetime of the native context.
        self._native_buffers = arrays
        self._native_addresses = tuple(v.ctypes.data for v in arrays)
        self._nslots = max(int(self.edges[:,3].max()) + 2, self._nstep + 1)
        if self._nslots >= 2**31 or self._nslots * len(self.cells) * 4 >= 2**31:
            raise ValueError("time grid exceeds the backend queue index range")
        self._ctx=self._lib.neural_new(len(self.cells),len(self.pathways),self._nslots,
                                      self.dt_ms,par["slow_rate_tau_ms"],par["rate_filter_initial_Hz"],*[v.ctypes.data for v in arrays])
        if not self._ctx:raise MemoryError("Cannot allocate spiking network")
        io=par["io_escape"]
        if not self._lib.neural_set_io_escape(self._ctx,self.seed,io["lambda0_per_ms"],io["tau_voltage_mV"]):
            self.close()
            raise ValueError("Invalid or unallocated IO escape mechanism")
        duty=float(par["stance_fraction"] if stance_fraction is None else stance_fraction)
        if duty != 0.0 and not 0.5 <= duty <= .9:
            raise ValueError("Stance command fraction must be zero (harmonic reference) or in [0.5,0.9]")
        burst = par["swing_burst"] if swing_burst is None else swing_burst
        self._lib.neural_set_stance(self._ctx,duty,int(burst))
        if not self._lib.neural_set_membrane(self._ctx, self._solver_index):
            self.close()
            raise MemoryError("cannot initialize membrane scheme")

    @property
    def membrane_solver(self):
        return self._membrane_solver

    def numerical_status(self):
        if not self._ctx:
            raise RuntimeError("Closed circuit")
        row = np.empty(6, np.float64)
        self._lib.neural_numerics(self._ctx, row.ctypes.data)
        if row[0] != self._solver_index:
            raise RuntimeError("native solver mismatch")
        return dict(membrane_solver=self.membrane_solver, dt_ms=self.dt_ms,
                    max_hG_over_C=float(row[1]), peak_tick=int(row[2]) if row[4] else None,
                    peak_gid=int(row[3]) if row[4] else None, membrane_updates=int(row[4]),
                    updates_over_one=int(row[5]), euler_guard=self.membrane_solver == "euler",
                    conductance_sample="right" if self._solver_index == 0 else "midpoint",
                    spike_check="right_edge", refractory_steps_excluded=True,
                    cross_grid_convergence_verified=False)

    @property
    def mode(self):
        return self._mode

    @mode.setter
    def mode(self,value):
        if value not in MODES:raise ValueError(f"Unknown neural mode {value}")
        self._mode=value

    @property
    def time_ms(self):
        return self._tick*self.dt_ms

    def observe_ports(self):
        """Begin a new observation window without resetting any synaptic or neural states."""
        if not self._ctx:
            raise RuntimeError("Closed circuit")
        self._observation = np.zeros((len(self.cells),3,7),dtype=np.float64)
        self._lib.neural_reset_port_area(self._ctx)
        self._observation_start = self._tick

    def port_stats(self):
        """Return per GID x (EX,IN,SLOW) sums for [window_start,current_tick)."""
        if not self._ctx or self._observation is None or self._tick <= self._observation_start:
            raise RuntimeError("No completed input observation")
        if not np.isfinite(self._observation).all():
            raise FloatingPointError("non-finite input observations")
        return self._observation.copy()

    def track_port_sources(self, start_tick):
        """Install shadow queues before t=0 to keep pre-window alpha history."""
        start_tick = _integer(start_tick, "source observation start", 0, 2**31)
        if (not self._ctx or self._source_start is not None
                or not self._lib.neural_track_sources(self._ctx,start_tick)):
            raise RuntimeError("source monitoring requires a fresh, unqueued circuit")
        self._source_start = start_tick

    def port_sources(self):
        """Separate positive call counts before merging and delivered alpha stats by source."""
        return self._read_source_stats()

    def _read_source_stats(self):
        n = len(self.cells)
        delivered = np.empty((3,n,3,7),dtype=np.float64)
        arrivals = np.empty((2,n,4,2),dtype=np.float64)
        if (not self._ctx or self._source_start is None or not self._lib.neural_source_stats(
                self._ctx,n,self._source_start,self._tick,delivered.ctypes.data,arrivals.ctypes.data)):
            raise RuntimeError("no completed source observation")
        return {"delivered":delivered,"arrivals":arrivals}

    def verify_port_export(self, stats, sources, start_tick):
        """Catch a lost axis, an altered array or a stale window at the Python boundary."""
        if (type(sources) is not dict or sources.keys()!={"delivered","arrivals"}
                or self._observation_start!=start_tick or self._source_start!=start_tick
                or type(stats) is not np.ndarray or not np.array_equal(stats,self._observation)):
            raise RuntimeError("port observer window or combined export changed")
        for name, raw in self._read_source_stats().items():
            out=sources[name]
            if (type(out) is not np.ndarray or out.dtype!=raw.dtype or not np.array_equal(raw,out)):
                raise RuntimeError("source observation differs from the native record")

    def _area_guards(self, start_tick):
        """Unrounded low-range sums in nS ms times 2**256, for linearity checks."""
        out = np.empty((4,len(self.cells),3),dtype=np.float64)
        if (not self._ctx or self._observation is None or self._observation_start!=start_tick or
                not self._lib.neural_area_guards(self._ctx,len(self.cells),start_tick,self._tick,
                                                 self._observation.ctypes.data,out.ctypes.data)):
            raise RuntimeError("low-range observations do not share a time window")
        return out

    @staticmethod
    def _current_array(values, size):
        _check_observed(values)
        data = np.asarray(values)
        if data.shape != (size,) or data.dtype.kind not in "fiu" or not np.isfinite(data).all():
            raise ValueError("invalid current array in pA")
        array = np.ascontiguousarray(data, dtype=np.float64)
        if not np.isfinite(array).all():
            raise ValueError("unrepresentable current in pA")
        return array

    def advance(self,phase_rad,engagement,spindle,load,shear=None,*,dc_pA=None,step_current_pA=None,neural_steps=None):
        """Integrate one block. Optional inward-positive currents are additive, never conductances.

        dc_pA is one value per GID. step_current_pA is (gid, vector of values known
        at the left edges of this block). The caller handles acquisition latency.
        Both arrays live only through the synchronous native call.
        """
        steps=self._nstep if neural_steps is None else _integer(neural_steps,"neural steps",1,self._nstep+1)
        self._input[:4]=_command(phase_rad,(4,))
        self._input[4:20]=_command(spindle,(4,4),lower=0.).reshape(16)
        self._input[20:24]=_command(load,(4,),lower=0.)
        self._input[24:28]=0 if shear is None else _command(shear,(4,),lower=-1.)
        if not np.isfinite(self._input).all() or not _finite(engagement) or not 0<=engagement<=1:
            raise ValueError("Invalid neural inputs")
        if not self._ctx: raise RuntimeError("Closed circuit")
        if self._tick + steps + self._nslots >= 2**31:
            raise OverflowError("tick exceeds native event clock range")
        dc_ptr = wave_ptr = stats_ptr = None
        wave_gid = -1
        if dc_pA is not None:
            dc = self._current_array(dc_pA, len(self.cells))
            if np.any(dc[self.starts[POPULATIONS.index("Ia")]:] != 0):
                raise ValueError("phase encoders have no current input")
            dc_ptr = dc.ctypes.data
        if step_current_pA is not None:
            gid, values = step_current_pA
            wave_gid = _integer(gid,"current target",0,self.starts[POPULATIONS.index("Ia")])
            wave = self._current_array(values, steps)
            wave_ptr = wave.ctypes.data
        if self._observation is not None:
            stats_ptr = self._observation.ctypes.data
        mode = MODES[self.mode]
        ports = (dc_ptr, wave_gid, wave_ptr, stats_ptr, self._wave_charge.ctypes.data)
        ok = self._lib.neural_advance(self._ctx,steps,mode,float(engagement),*ports)
        if ok != 1:
            diagnostics = self.numerical_status() if ok == -2 else None
            self.close()
            if ok == -2:
                raise MonotonicityError(diagnostics)
            if ok == -3:
                raise RuntimeError("native waveform target, step count or command missing")
            if ok < 0:
                raise FloatingPointError("non-finite neural state")
            raise MemoryError("Cannot save spike events")
        if not self._lib.neural_check_interval(self._ctx,self._tick,self._tick+steps,mode,
                                               float(engagement),self._input.ctypes.data,*ports,self._solver_index):
            self.close()
            raise RuntimeError("native interval, mode or command differs from requested update")
        self._tick+=steps
        return self._motor.astype(np.int32)

    @staticmethod
    def _conductance_matrix(values, channels, steps, name):
        _check_observed(values)
        array = np.asarray(values)
        if (array.shape != (channels, steps) or array.dtype.kind not in "fiu"
                or not np.all(np.isfinite(array)) or np.any(array < 0)):
            raise ValueError(f"{name} must be a finite non-negative (channel, step) array")
        out = np.ascontiguousarray(array, dtype=np.float64)
        if not np.isfinite(out).all() or np.any(out < 0):
            raise ValueError(f"{name} is not representable as float64")
        return out

    def advance_conductance(self, phase_rad, engagement, spindle, load, shear=None, *,
                            target_gids, g_fast_ns, g_k_us_ns, g_gaba_tonic_ns,
                            e_fast_mv, e_k_us_mv, e_gaba_tonic_mv,
                            dc_pA=None, neural_steps=None):
        """Advance an explicit per-GID conductance packet.

        Each target receives its own ``(g_fast, g_K, g_GABA)`` waveform in nS
        on the common network clock.  The native entry validates all IDs,
        reversals and samples before changing state.  This is an engineering
        transport API only.  It does not grant calibrated TUS or biological
        mechanism status to the supplied packet.
        """
        steps = self._nstep if neural_steps is None else _integer(
            neural_steps, "neural steps", 1, self._nstep + 1
        )
        self._input[:4] = _command(phase_rad, (4,))
        self._input[4:20] = _command(spindle, (4, 4), lower=0.).reshape(16)
        self._input[20:24] = _command(load, (4,), lower=0.)
        self._input[24:28] = 0 if shear is None else _command(shear, (4,), lower=-1.)
        if not np.isfinite(self._input).all() or not _finite(engagement) or not 0 <= engagement <= 1:
            raise ValueError("Invalid neural inputs")
        if not self._ctx:
            raise RuntimeError("Closed circuit")
        if self._tick + steps + self._nslots >= 2**31:
            raise OverflowError("tick exceeds native event clock range")

        gids = np.asarray(target_gids)
        if gids.ndim != 1 or gids.size == 0 or gids.dtype.kind not in "iu":
            raise ValueError("target_gids must be a non-empty integer vector")
        gids = np.ascontiguousarray(gids, dtype=np.int32)
        if np.any(gids < 0) or np.any(gids >= len(self.cells)) or np.any(np.diff(gids) <= 0):
            raise ValueError("target_gids must be sorted, unique and in range")
        if np.any(gids >= self.starts[POPULATIONS.index("Ia")]):
            raise ValueError("phase encoders cannot receive continuous conductance")
        channels = int(gids.size)
        fast = self._conductance_matrix(g_fast_ns, channels, steps, "g_fast_ns")
        potassium = self._conductance_matrix(g_k_us_ns, channels, steps, "g_k_us_ns")
        gaba = self._conductance_matrix(g_gaba_tonic_ns, channels, steps, "g_gaba_tonic_ns")
        reversals = []
        for values, name in ((e_fast_mv, "e_fast_mv"), (e_k_us_mv, "e_k_us_mv"),
                             (e_gaba_tonic_mv, "e_gaba_tonic_mv")):
            array = np.asarray(values)
            if array.shape != (channels,) or array.dtype.kind not in "fiu" or not np.all(np.isfinite(array)):
                raise ValueError(f"{name} must be a finite vector with one value per target")
            reversals.append(np.ascontiguousarray(array, dtype=np.float64))
        dc_ptr = None
        if dc_pA is not None:
            dc = self._current_array(dc_pA, len(self.cells))
            if np.any(dc[self.starts[POPULATIONS.index("Ia")]:] != 0):
                raise ValueError("phase encoders have no current input")
            dc_ptr = dc.ctypes.data
        stats_ptr = None if self._observation is None else self._observation.ctypes.data
        refractory = np.zeros((channels, steps), dtype=np.uint8, order="C")
        mode = MODES[self.mode]
        charge_ptr = self._wave_charge.ctypes.data
        ok = self._lib.neural_advance_conductance(
            self._ctx, steps, mode, float(engagement), dc_ptr, channels,
            gids.ctypes.data, fast.ctypes.data, potassium.ctypes.data, gaba.ctypes.data,
            reversals[0].ctypes.data, reversals[1].ctypes.data, reversals[2].ctypes.data,
            stats_ptr, charge_ptr, refractory.ctypes.data,
        )
        if ok != 1:
            diagnostics = self.numerical_status() if ok == -2 else None
            self.close()
            if ok == -2:
                raise MonotonicityError(diagnostics)
            if ok < 0:
                raise FloatingPointError("non-finite neural state in conductance transport")
            raise ValueError("native conductance packet was rejected before completion")
        if not self._lib.neural_check_conductance_interval(
                self._ctx, self._tick, self._tick + steps, mode, float(engagement),
                self._input.ctypes.data, dc_ptr, steps, channels, gids.ctypes.data,
                fast.ctypes.data, potassium.ctypes.data, gaba.ctypes.data,
                reversals[0].ctypes.data, reversals[1].ctypes.data, reversals[2].ctypes.data,
                stats_ptr, charge_ptr, self._solver_index):
            self.close()
            raise RuntimeError("native conductance interval differs from requested packet")
        self._tick += steps
        self._lib.neural_clear_conductance(self._ctx)
        return self._motor.astype(np.int32), refractory.copy()

    def advance_multi_synaptic(self, phase_rad, engagement, spindle, load, shear=None, *,
                               target_gids, epsc_inward_pA, ipsc_inward_pA,
                               dc_pA=None, neural_steps=None):
        """Advance independent per-GID EPSC/IPSC current waveforms.

        EPSC and IPSC arrays use inward-positive pA and a common C-contiguous
        ``(channel, step)`` clock.  The ABI is deliberately separate from the
        legacy one-channel signed-current and continuous TUS-conductance paths.
        This method reports four charge values per channel and a refractory
        raster.  It provides engineering delivery only and makes no pathway
        assignment such as MF, PC or local inhibition.
        """
        steps = self._nstep if neural_steps is None else _integer(
            neural_steps, "neural steps", 1, self._nstep + 1
        )
        self._input[:4] = _command(phase_rad, (4,))
        self._input[4:20] = _command(spindle, (4, 4), lower=0.).reshape(16)
        self._input[20:24] = _command(load, (4,), lower=0.)
        self._input[24:28] = 0 if shear is None else _command(shear, (4,), lower=-1.)
        if not np.isfinite(self._input).all() or not _finite(engagement) or not 0 <= engagement <= 1:
            raise ValueError("Invalid neural inputs")
        if not self._ctx:
            raise RuntimeError("Closed circuit")
        if self._tick + steps + self._nslots >= 2**31:
            raise OverflowError("tick exceeds native event clock range")
        gids = np.asarray(target_gids)
        if gids.ndim != 1 or gids.size == 0 or gids.dtype.kind not in "iu":
            raise ValueError("target_gids must be a non-empty integer vector")
        gids = np.ascontiguousarray(gids, dtype=np.int32)
        if np.any(gids < 0) or np.any(gids >= len(self.cells)) or np.any(np.diff(gids) <= 0):
            raise ValueError("target_gids must be sorted, unique and in range")
        if np.any(gids >= self.starts[POPULATIONS.index("Ia")]):
            raise ValueError("phase encoders cannot receive synaptic current")
        channels = int(gids.size)
        epsc = ipsc = None
        # Current arrays may legitimately be signed, unlike conductances.
        for name, values in (("epsc_inward_pA", epsc_inward_pA),
                             ("ipsc_inward_pA", ipsc_inward_pA)):
            _check_observed(values)
            raw = np.asarray(values)
            if raw.shape != (channels, steps) or raw.dtype.kind not in "fiu" or not np.all(np.isfinite(raw)):
                raise ValueError(f"{name} must be a finite (channel, step) array")
            converted = np.ascontiguousarray(raw, dtype=np.float64)
            if not np.isfinite(converted).all():
                raise ValueError(f"{name} is not representable as float64")
            if name == "epsc_inward_pA":
                epsc = converted
            else:
                ipsc = converted
        dc_ptr = None
        if dc_pA is not None:
            dc = self._current_array(dc_pA, len(self.cells))
            if np.any(dc[self.starts[POPULATIONS.index("Ia")]:] != 0):
                raise ValueError("phase encoders have no current input")
            dc_ptr = dc.ctypes.data
        stats_ptr = None if self._observation is None else self._observation.ctypes.data
        charge = np.zeros((channels, 4), dtype=np.float64)
        refractory = np.zeros((channels, steps), dtype=np.uint8, order="C")
        mode = MODES[self.mode]
        ok = self._lib.neural_advance_multi(
            self._ctx, steps, mode, float(engagement), dc_ptr, channels,
            gids.ctypes.data, epsc.ctypes.data, ipsc.ctypes.data,
            stats_ptr, charge.ctypes.data, refractory.ctypes.data,
        )
        if ok != 1:
            diagnostics = self.numerical_status() if ok == -2 else None
            self.close()
            if ok == -2:
                raise MonotonicityError(diagnostics)
            if ok < 0:
                raise FloatingPointError("non-finite neural state in multi-channel replay")
            raise ValueError("native multi-channel packet was rejected before completion")
        if not self._lib.neural_check_multi_interval(
                self._ctx, self._tick, self._tick + steps, mode, float(engagement),
                self._input.ctypes.data, dc_ptr, steps, channels, gids.ctypes.data,
                epsc.ctypes.data, ipsc.ctypes.data, charge.ctypes.data,
                refractory.ctypes.data, stats_ptr, self._solver_index):
            self.close()
            raise RuntimeError("native multi-channel interval differs from requested packet")
        self._tick += steps
        self._lib.neural_clear_multi(self._ctx)
        return self._motor.astype(np.int32), refractory.copy(), charge.copy()

    def observe_waveform(self, gid, ticks):
        """Register one complete replay and keep both native destinations alive."""
        gid = _integer(gid, "waveform GID", 0, self.starts[POPULATIONS.index("Ia")])
        ticks = _integer(ticks, "waveform duration", 1, 2**31)
        if not self._ctx or self._wave_audit is not None or self._tick:
            raise RuntimeError("waveform observer must be registered once before stepping")
        received = np.full(ticks, np.nan)
        excluded = np.full(ticks, 255, np.uint8)
        if not self._lib.neural_watch_waveform(self._ctx, gid, ticks, received.ctypes.data,
                                                excluded.ctypes.data):
            raise RuntimeError("native waveform audit could not be initialized")
        self._wave_audit = (received, excluded)

    def waveform_samples(self):
        if not self._ctx or self._wave_audit is None:
            raise RuntimeError("waveform observation not enabled")
        received, excluded = self._wave_audit
        if len(received)!=self._tick or not np.isfinite(received).all() or np.any(excluded>1):
            raise RuntimeError("native waveform observation incomplete")
        return received.copy(), excluded.copy()

    def waveform_charge(self):
        """Signed and absolute inward pA ms since t=0 for the waveform channel only."""
        if not self._ctx:
            raise RuntimeError("Closed circuit")
        if not np.isfinite(self._wave_charge).all():
            raise FloatingPointError("non-finite delivered waveform charge")
        keys=("applied_inward_pA_ms","refractory_excluded_inward_pA_ms",
              "applied_absolute_pA_ms","refractory_excluded_absolute_pA_ms")
        return dict(zip(keys,map(float,self._wave_charge)))

    @property
    def recent_motor_unit_counts(self):
        return self._units.astype(np.int32)

    def spikes(self):
        if not self._ctx: raise RuntimeError("Closed circuit")
        n=self._lib.neural_nevents(self._ctx)
        ticks=np.empty(n,np.int32); gid=np.empty(n,np.int32)
        self._lib.neural_events(self._ctx,ticks.ctypes.data,gid.ctypes.data)
        return ticks.astype(float)*self.dt_ms,gid

    def verified_events(self, times, ids):
        """Compare each exported timestamp and GID with the native event list and totals."""
        if (not self._ctx or not isinstance(times,np.ndarray) or not isinstance(ids,np.ndarray)
                or np.ma.is_masked(times) or np.ma.is_masked(ids) or times.dtype.kind not in "fiu"
                or times.ndim != 1 or ids.shape != times.shape or ids.dtype.kind not in "iu"
                or not np.isfinite(times).all() or np.any(ids < 0) or np.any(ids >= len(self.cells))):
            raise RuntimeError("invalid native event export")
        ticks = np.rint(times / self.dt_ms)
        if (np.any(ticks < 1) or np.any(ticks > self._tick)
                or not np.array_equal(times, ticks * self.dt_ms)):
            raise RuntimeError("native event off the integration grid")
        events = np.column_stack((ticks, ids)).astype(np.int32, order="C")
        order = events[:, 0].astype(np.int64) * len(self.cells) + events[:, 1]
        if (np.any(np.diff(order) <= 0)
                or not self._lib.neural_check_events(self._ctx,len(events),events.ctypes.data)):
            raise RuntimeError("mismatch in native event times, order or GIDs")
        observed = np.bincount(self._ip[events[:, 1], 0], minlength=len(self.population_names))
        if not np.array_equal(observed, self.population_counts):
            raise RuntimeError("native per-population counts differ from exported events")
        return events.astype("<i4", copy=False)

    def check_run(self, seed, dt_ms, mode, solver, start, stop):
        if not self._ctx or not self._lib.neural_check_run(
                self._ctx, seed, dt_ms, MODES[mode], MEMBRANE_SOLVERS.index(solver), start, stop):
            raise RuntimeError("native run configuration, clock or observation reset mismatch")

    def begin_terminal_window(self):
        """Start separate accumulators. Keep all synaptic, release and filter history."""
        if not self._ctx:
            raise RuntimeError("Closed circuit")
        self._lib.neural_reset_window(self._ctx)

    def terminal_dose(self, *, window=False):
        """Lat→VL projection impulses and delivered conductance area."""
        if not self._ctx: raise RuntimeError("Closed circuit")
        a=np.empty(3)
        read = self._lib.neural_window if window else self._lib.neural_dose
        read(self._ctx,a.ctypes.data)
        if not np.isfinite(a).all():
            raise FloatingPointError("non-finite terminal observation")
        return dict(zip(("native_arrived_peak_sum_nS","delivered_peak_sum_nS","delivered_alpha_area_nS_ms"),map(float,a)))

    def state(self,gid):
        if not self._ctx: raise RuntimeError("Closed circuit")
        gid = _integer(gid, "gid", 0, len(self.cells))
        out=np.empty(7)
        self._lib.neural_state(self._ctx,int(gid),out.ctypes.data)
        if self.cells[gid]["population"] in ("Ia","Skin"):
            return dict(encoder_phase_cycles=out[0])
        return dict(V_mV=out[0],g_ex_nS=out[2],g_in_nS=out[4],g_mf_slow_nS=out[6])

    def inject(self, population, local_id, ticks_ahead, receptor, weight):
        """Inject one future conductance event into a named population."""
        if not self._ctx:
            raise RuntimeError("Closed circuit")
        if population not in self._lookup:
            raise ValueError(f"unknown population: {population}")
        if population in ("Ia", "Skin"):
            raise ValueError("phase encoders have no conductance receptors")
        local_id = _integer(local_id, "local_id", 0, len(self._lookup[population]))
        ticks_ahead = _integer(ticks_ahead, "ticks_ahead", 1, self._nslots)
        receptor = _integer(receptor, "receptor", 0, len(PORTS))
        if ((PORTS[receptor] == "SLOW" and population != "Lat_E_L") or
                (PORTS[receptor] == "LATIN" and population != "VL_R")):
            raise ValueError(f"unsupported receptor {PORTS[receptor]} at {population}")
        if not _finite(weight) or weight < 0:
            raise ValueError("weight must be a finite nonnegative conductance in nS")
        gid = int(self._lookup[population][local_id])
        if not self._lib.neural_inject(self._ctx, gid, ticks_ahead, receptor, float(weight)):
            raise ValueError("future conductance event was rejected")
        return gid

    def population_gids(self, population):
        """Return stable global addresses for one registered population."""
        if population not in self._lookup:
            raise ValueError(f"Unknown population {population}")
        return self._lookup[population].copy()

    @property
    def injection_count(self):
        if not self._ctx:
            raise RuntimeError("Closed circuit")
        return int(self._lib.neural_injections(self._ctx))

    def check_injection(self, serial, gid, tick, receptor, peak):
        if not self._ctx or not self._lib.neural_check_injection(
                self._ctx, serial, gid, tick, receptor, peak):
            raise RuntimeError("native queue differs from scheduled injection")

    def inject_conductance(self, population, local_id, ticks_ahead, receptor, weight):
        """Queue one future conductance event without changing graph weights."""
        return self.inject(population, local_id, ticks_ahead, receptor, weight)

    def export_graph(self,directory):
        """Resolve all seed-specific identities, numerical constants, addresses, and port labels."""
        folder=Path(directory);folder.mkdir(parents=True,exist_ok=True)
        rows=[dict(row,C_pF=p[0],gL_nS=p[1],EL_mV=p[2],threshold_mV=p[3],reset_mV=p[4],
                   refractory_ms=p[5],bias_pA=p[6] if row["population"] not in ("Ia","Skin") else "",
                   initial_V_mV=p[10] if row["population"] not in ("Ia","Skin") else "",
                   tau_ex_ms=p[7],tau_in_ms=p[8],tau_slow_ms=p[9]) for row,p in zip(self.cells,self._fp)]
        for row,p in zip(rows,self._fp):
            encoder=row["population"] in ("Ia","Skin")
            row["equation"]=("phase_encoder" if encoder else "conductance_escape_IO"
                             if row["population"]=="IO_L" else "conductance_LIF")
            row["encoder_phase_initial_cycles"]=p[10] if encoder else ""
            row["baseline_encoder_Hz"]=p[6] if encoder else ""
            row["encoder_gain_Hz"]=p[11] if encoder else ""
            row["rhythm_gain_pA"]=p[11] if not encoder else ""
            if encoder:
                for key in ("C_pF","gL_nS","EL_mV","threshold_mV","reset_mV","refractory_ms","tau_ex_ms","tau_in_ms","tau_slow_ms"):
                    row[key]=""
            elif row["population"]!="Lat_E_L":
                row["tau_slow_ms"]=""
        for name,records in (("cells.csv",rows),("pathways.csv",self.pathways)):
            with (folder/name).open("w",newline="") as out:
                writer=csv.DictWriter(out,fieldnames=records[0]);writer.writeheader();writer.writerows(records)
        with (folder/"edges.csv.gz").open("wb") as stream:
            import io
            with gzip.GzipFile(filename="",mode="wb",fileobj=stream,mtime=0) as packed,io.TextIOWrapper(packed,encoding="utf-8",newline="") as out:
                w=csv.writer(out);w.writerow(("source_gid","target_gid","path_id","delay_ms","receptor"))
                w.writerows((i,j,k,d*self.dt_ms,PORTS[p]) for i,j,k,d,p in self.edges)
        return hashlib.sha256(self.edges.astype("<i4").tobytes()).hexdigest()

    def close(self):
        if self._ctx:
            self._lib.neural_free(self._ctx);self._ctx=None

    def __del__(self):
        if getattr(self,"_ctx",None):self.close()
