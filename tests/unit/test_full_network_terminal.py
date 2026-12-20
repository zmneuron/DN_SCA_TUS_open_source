"""Reject corrupt finite exposure totals, retain history, and label rate substitutes."""
import json
import math

import numpy as np
import pytest

from dn_sca_tus.full_network import DiseaseProfile, FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit

KEYS = ("native_arrived_peak_sum_nS","delivered_peak_sum_nS","delivered_alpha_area_nS_ms")


@pytest.mark.parametrize("window",[False,True])
@pytest.mark.parametrize("fault",["arrived","delivered","area","other_window","omitted","extra",
                                   "negative","flag","infinite","nan","false_positive"])
def test_invalid_terminal_export_never_publishes(tmp_path,monkeypatch,window,fault):
    read = NeuralCircuit.terminal_dose
    def replace(net, *, window=False, target=window):
        v = read(net,window=window)
        if window==target:
            if fault in ("arrived","delivered","area"):
                v[KEYS[("arrived","delivered","area").index(fault)]] += .25
            if fault=="other_window":
                return read(net,window=not window)
            if fault=="omitted":
                v.pop(KEYS[0])
            if fault=="extra":
                v["accidental"]=0.
            for name,number in (("negative",-1.),("flag",True),("infinite",math.inf),
                                ("nan",math.nan),("false_positive",1e-20)):
                if fault==name:
                    v[KEYS[2]]=number
        return v
    monkeypatch.setattr(NeuralCircuit,"terminal_dose",replace)
    runner = FullNetworkRunner(build_default_manifest(),mode="MP" if fault=="false_positive" else "MR")
    path = tmp_path/"should_not_succeed.json"
    with pytest.raises((ValueError,ArithmeticError,RuntimeError),match="projection|terminal"):
        runner.run("H_sham",duration_ms=1.5,observation_start_ms=1.,output=path)
    assert not path.exists()


@pytest.mark.parametrize("mode",["M0","MR","MP"])
@pytest.mark.parametrize("solver",["euler","exponential_midpoint"])
def test_cold_receptor_projection_is_not_a_zero_control(mode,solver,tmp_path):
    f = tmp_path/"short.json"
    r = FullNetworkRunner(build_default_manifest(),mode=mode,membrane_solver=solver).run(
        "D_sham",duration_ms=1.5,observation_start_ms=1.,output=f)
    d = r.terminal_projection
    assert d==json.loads(f.read_text())["terminal_projection"]
    assert d["mode"]==mode and d["checked_from_spikes"] and d["edge_count"]==768
    assert d["target_count"]==d["source_count"]==64 and d["alpha_tau_ms"]==1.
    assert d["window"]["arrived_contacts"]==0 and d["window"]["start_tick"]==10
    assert d["window"]["initial_fraction"]==(None if mode=="MP" else 1.)
    assert d["window"]["area_right_nS_ms"]==pytest.approx(
        {"M0":24.36861035489055,"MR":24.218646675577443,"MP":0.}[mode])
    assert not d["trajectory_convergence_verified"] and not d["is_acoustic_dose"]


@pytest.mark.parametrize("mode",["M0","MR","MP"])
@pytest.mark.parametrize("weight",[0.,.41])
def test_different_tau_and_zero_override_with_and_without_tracking(mode,weight):
    profile = DiseaseProfile("projection_probe",{"Lat_to_VL":weight},
                             intrinsic_overrides={"VL_R":{"tau_ex_ms":1.7}})
    x = FullNetworkRunner(build_default_manifest(),mode=mode,dt_ms=.05,
                          disease_profiles={"SCA_unspecified":profile})
    kw = dict(duration_ms=20.,observation_start_ms=10.)
    r = x.run("D_sham",**kw)
    r2 = x.run("D_sham",record_inputs=True,**kw)
    assert r.spike_sha256==r2.spike_sha256 and r.terminal_projection==r2.terminal_projection
    w = r.terminal_projection["window"]
    assert r.terminal_projection["alpha_tau_ms"]==1.7
    assert r.terminal_projection["contact_peak_nS"]==weight
    assert w["area_right_nS_ms"]==pytest.approx(r.terminal_window[KEYS[2]])
    assert w["arrived_contacts"]*weight==pytest.approx(r.terminal_window[KEYS[0]])
    assert (w["area_exact_nS_ms"]>0)==bool(weight)
    assert (w["origins"]["initial"]["area_exact_nS_ms"]>0)==bool(weight and mode!="MP")
    for k in ("before","within"):
        assert (w["origins"][k]["area_right_nS_ms"]>0)==bool(weight and mode!="M0")


@pytest.mark.parametrize("key",["_paths","_fp","edges"])
def test_modified_static_projection_table(tmp_path,monkeypatch,key):
    original = NeuralCircuit.terminal_dose
    def mutate(net, *, window=False):
        original_read = original(net,window=window)
        if window:
            i = np.flatnonzero(net.edges[:,4]==3)[0]
            if key=="edges":
                net.edges[i,3] += 1
            elif key=="_fp":
                net._fp[net.edges[i,1],7] += .07
            else:
                net._paths[net.edges[i,2],0] += .1
        return original_read
    monkeypatch.setattr(NeuralCircuit,"terminal_dose",mutate)
    f = tmp_path/"tamper.json"
    with pytest.raises((ValueError,ArithmeticError,RuntimeError),match="projection|terminal"):
        FullNetworkRunner(build_default_manifest()).run("H_sham",duration_ms=1.,output=f)
    assert not f.exists()

@pytest.mark.parametrize("tau",[.005, .17,1.,7.,1e5,1e10,1e14])
@pytest.mark.parametrize("start,stop,at",[(0,1,0),(1,8,1),(73,88,25),(500,502,70),(5000,5010,3)])
def test_alpha_analytic_weights_against_decimal(tau,start,stop,at):
    import decimal as dec
    from dn_sca_tus.full_network.terminal import _alpha_weights
    right,exact = _alpha_weights(np.array([at]),.1,tau,start,stop)
    with dec.localcontext() as ctx:
        ctx.prec=80
        h,t = dec.Decimal(".1"),dec.Decimal(str(tau))
        def tail(j):
            x = max(0,j-at)*h/t
            return t*(1+x)*(1-x).exp()
        ref = tail(start)-tail(stop)
        sampled = dec.Decimal(0)
        for k in range(max(start,at)+1,stop+1):
            x = (k-at)*h/t
            sampled += h*x*(1-x).exp()
        for obs,expected in ((right[0],float(sampled)),(exact[0],float(ref))):
            assert obs==pytest.approx(expected,rel=1e-11,abs=1e-312)


@pytest.mark.parametrize("mode",["MP","MR","M0"])
def test_pending_edge_and_split_window_accounting(mode):
    from dn_sca_tus.full_network.terminal import Projection
    # Artificial two-source channel, of which only GID 0 projects.
    spec = Projection(mode,.1,2,1.,1.,0.,100.,2,(2,0),"test")
    events = np.array([[1,0],[1,1],[2,0],[3,0],[4,0],[5,0]],dtype=np.int32)
    p = np.array([0.,0.,0.,2.,2.])
    if mode=="MR":
        d = math.exp(-.1/100.)
        p = (1-d)*np.convolve(p,d**np.arange(5))[:5]
    if mode=="M0":
        p[:] = 0.
    grid = np.arange(1,6)*.1
    obs = np.convolve(p,grid*np.exp(1.-grid))[:5]
    def fixture(a):
        return dict(zip(KEYS,(4. if a==0 else 2.,float(p[a:].sum()),float(.1*obs[a:].sum()))))
    x = spec.evaluate(events,4,5,fixture(0),fixture(4))
    assert (x["emitted_contacts"],x["pending_contacts"],x["pending_at_stop"])==(10,6,2)
    assert x["window"]["contacts_at_start"]==2
    assert (x["window"]["origins"]["before"]["area_right_nS_ms"]>0)==(mode!="M0")
