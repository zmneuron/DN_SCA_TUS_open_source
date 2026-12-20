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
