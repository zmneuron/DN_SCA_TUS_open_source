"""Paired replay through the production membrane and receptor kernel (one VL target)."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np

from model.neural import HERE, MODES, PORTS, POPULATIONS, _library


def replay(dt, leak, hold_mV, mode, pattern):
    par=json.loads((HERE/"neural_parameters.json").read_text())
    _,cap,_,el,thr,reset,ref,_,te,ti,ts,_=par["populations"]["VL_R"]
    # Work directly with one real kernel target; its 12 presynaptic event timestamps are prescribed.
    ip=np.array([[POPULATIONS.index("VL_R"),-1,-1,0]],np.int32)
    fp=np.array([[cap,leak,el,thr,reset,ref,leak*(hold_mV-el),te,ti,ts,hold_mV,0,0]],np.float64)
    offsets=np.array([0,0],np.int32); edges=np.zeros((0,4),np.int32)
    paths=np.array([[1.,0.,0.,0.,1.]])
    counts=np.zeros(len(POPULATIONS),np.int64); inputs=np.zeros(28); motor=np.zeros(16); units=np.zeros(128)
    lib=_library()
    lib.neural_inject.argtypes=[ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,ct.c_double]
    route=par["new_paths"]["Lat_to_VL"]; delay=route[4];w=route[5]
    delay_ticks=round(delay/dt)
    arrays=(ip,fp,offsets,edges,paths,counts,inputs,motor,units)
    ctx=lib.neural_new(1,1,delay_ticks+2,dt,par["slow_rate_tau_ms"],0.,*[a.ctypes.data for a in arrays])
    if not ctx:raise MemoryError
    sources={"synchronous":np.full(12,100.),"phase_shift":np.full(12,108.),
             "dispersed":100.+np.arange(12)-5.5,"blank":np.array([])}[pattern]
    onsets,number=np.unique(np.rint(sources/dt).astype(int),return_counts=True)
    events=dict(zip(onsets,number))
    trace=np.empty(7);peak=-np.inf;baseline=None
    try:
        for tick in range(round(180/dt)):
            if tick in events:
                for _ in range(events[tick]):
                    assert lib.neural_inject(ctx,0,delay_ticks,PORTS.index("LATIN"),w)
            if not lib.neural_advance(ctx,1,MODES[mode],0.):raise MemoryError
            if tick==round(85/dt):
                lib.neural_state(ctx,0,trace.ctypes.data);baseline=trace[0]
            if tick>=round(90/dt):
                lib.neural_state(ctx,0,trace.ctypes.data);peak=max(peak,trace[0])
        dose=np.zeros(3);lib.neural_dose(ctx,dose.ctypes.data)
        n=lib.neural_nevents(ctx);t=np.empty(n,np.int32);g=np.empty(n,np.int32)
        lib.neural_events(ctx,t.ctypes.data,g.ctypes.data)
    finally:
        lib.neural_free(ctx)
    return dict(pattern=pattern,mode=mode,dt_ms=dt,gL_nS=leak,C_pF=cap,tau_m_ms=cap/leak,
                R_input_MOhm=1000/leak,hold_mV=hold_mV,actual_preevent_mV=baseline,
                source_times_ms=sources.tolist(),source_ids=list(range(len(sources))),
                coincidences_within_0p1ms=sum(abs(a-b)<=.1 for i,a in enumerate(sources) for b in sources[:i]).item() if len(sources)>1 else 0,
                dose_native_arrived_nS=float(dose[0]),dose_delivered_nS=float(dose[1]),
                delivered_alpha_area_nS_ms=float(dose[2]),voltage_peak_sampled_mV=float(peak),
                response_spike_times_ms=np.round(t*dt,5).tolist())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    rows=[replay(dt,leak,-56.,mode,pattern) for dt in (.1,.05) for leak in (10.,20.,30.)
          for mode in ("MP","MR") for pattern in ("blank","synchronous","phase_shift","dispersed")]
    for r in rows:
        assert abs(r["actual_preevent_mV"]+56)<1e-5
        assert abs(r["dose_native_arrived_nS"]-len(r["source_times_ms"]))<1e-7
    ref=[r for r in rows if r["mode"]=="MP"]
    for dt in (.1,.05):
        for g in (10.,20.,30.):
            cases={r["pattern"]:r for r in ref if r["dt_ms"]==dt and r["gL_nS"]==g}
            assert not cases["blank"]["response_spike_times_ms"]
            for key in ("phase_shift","dispersed"):
                assert abs(cases[key]["delivered_alpha_area_nS_ms"]-cases["synchronous"]["delivered_alpha_area_nS_ms"])<.001
            a=cases["synchronous"]["response_spike_times_ms"]
            b=cases["phase_shift"]["response_spike_times_ms"]
            assert np.allclose(np.array(a)+8.,b) and len(a)==int(g in (10.,20.))
            assert len(cases["dispersed"]["response_spike_times_ms"])==int(g==10.)
    result=dict(protocol="one VL receiver, same production membrane/alpha kernel, DC-compensated hold at -56 mV, 12 identified sources x 1 spike each and 3 ms delay. M0/blank not used for biological interpretation. MR has a causal tail extending beyond 180 ms; captured area reported through 180 ms.",
                cases=rows,passed=True)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__": main()
