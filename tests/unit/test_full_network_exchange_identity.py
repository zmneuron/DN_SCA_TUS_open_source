"""Recheck the returned native packet against the request before using its denominators."""
import copy
import json

import numpy as np
import pytest

from dn_sca_tus.full_network import FullNetworkRunner, NetworkState, build_default_manifest
from dn_sca_tus.full_network import mechanism as engine

M = build_default_manifest()
ST = NetworkState("base",{}, {})
SEED = 20261219
LAT = "Lat_E_L"


@pytest.fixture(scope="module")
def original():
    receipt, raw = FullNetworkRunner(M,seed=SEED).run_raw(
        "D_sham",duration_ms=1.,observation_start_ms=.5,record_inputs=True)
    return raw,dict(receipt.terminal_window)


def exchange(**kwargs):
    return engine.four_network_exchange_raw(
        M,disease_input=ST,tus_input=ST,disease_intrinsic={},tus_intrinsic={},
        seed=SEED,dt_ms=.1,exchange_ms=.5,start_ms=.5,duration_ms=1.,
        readout_population=LAT, **kwargs)


def test_native_control_preserved_once_reused_as_a_synthetic_identity(original,monkeypatch):
    monkeypatch.setattr(engine,"_run_state",lambda *a,**kw:copy.deepcopy(original))
    result, rows = exchange()
    assert set(rows)=={"DD","UD","DU","UU"}
    assert [result.delta_input,result.delta_intrinsic,result.delta_total,result.interaction]==[0.]*4
    assert not result.biological_validation and not result.animal_count
    assert result.readout_scope["native_metadata_present"] is True
    assert result.readout_scope["contrast_basis"] == "exact_reduction_of_represented_cells"
    json.dumps(result.to_dict(),allow_nan=False)


def test_partial_engineering_packet_cannot_assert_biological_evidence(original,monkeypatch):
    def corrupt(*args, **kwargs):
        row, dose = copy.deepcopy(original)
        receipt = row["receipt"]
        for key in ("model_id", "backend_status", "command_clock", "mode",
                    "port_observation", "terminal_projection", "behavior", "motor_output"):
            receipt.pop(key, None)
        row.pop("port_stats", None)
        row.pop("port_sources", None)
        receipt["biological_validation"] = True
        return row, dose

    monkeypatch.setattr(engine, "_run_state", corrupt)
    with pytest.raises(ValueError, match="biological validation"):
        exchange(record_inputs=False)


def alter(fault, data, dose):
    r = data["receipt"]
    ports = r["port_observation"]
    split = ports["source_split"]
    if fault=="boundary_swap":
        groups=data["population_gids"]
        a,b=groups[LAT],groups["PC_L"]
        assert (b[-1],a[0])==(1581,1582)
        a[0],b[-1]=b[-1],a[0]
        n = np.bincount(data["spike_ids"],minlength=2576)
        r["population_spike_counts"]={pop:int(n[ids].sum()) for pop,ids in groups.items()}
    elif fault=="wrong_seed": r["seed"]+=1
    elif fault=="wrong_model": r["model_id"]="other"
    elif fault=="wrong_mode": r["mode"]="MR"
    elif fault=="wrong_status": r["backend_status"]="other"
    elif fault=="wrong_full_duration":
        data["duration_ms"]=r["duration_ms"]=2.
    elif fault=="wrong_time_step":
        data["spike_times"]*=.5
        r["dt_ms"]=r["numerics"]["dt_ms"]=.05
    elif fault=="wrong_exchange_step": r["exchange_ms"]=.1
    elif fault=="wrong_solver": r["numerics"]["membrane_solver"]="exponential_midpoint"
    elif fault=="wrong_terminal_window": r["terminal_window_ms"]=[0.,1.]
    elif fault=="wrong_dose": dose["delivered_alpha_area_nS_ms"]=.125
    elif fault=="wrong_clock_start": r["command_clock"]["native_start_window_tick"]=0
    elif fault=="wrong_clock_stop": r["command_clock"]["native_end_tick"]+=1
    elif fault=="wrong_clock_count": r["command_clock"]["native_events_verified"]+=1
    elif fault=="wrong_clock_check": r["command_clock"]["native_run_verified"]=1
    elif fault=="wrong_topology": r["graph"]["topology_sha256"]="2"*64
    elif fault=="wrong_scaffold": r["graph"]["manifest_scaffold_sha256"]="2"*64
    elif fault=="wrong_address_total": r["dynamic_backend_edges"]-=1
    elif fault=="wrong_core_total": r["registered_backend_edges"]-=1
    elif fault=="wrong_path_total": r["dynamic_backend_pathways"]-=1
    elif fault=="wrong_structure_seed": r["graph"]["structure_seed"]+=1
    elif fault=="wrong_profile": r["disease_profile"]="SCA3"
    elif fault=="wrong_disease_status": r["disease_status"]="profiled_hypothesis"
    elif fault=="animals": r["animal_count"]=1
    elif fault=="biology": r["biological_validation"]=True
    elif fault=="wrong_support_flag": r["behavior"]["incomplete"]=False
    elif fault=="wrong_behavior": r["behavior"]["valid_steps"]=57
    elif fault=="fake_start": ports["start_ms"]=0.
    elif fault=="fake_split_start": split["start_tick"]=0
    elif fault=="fake_split_end": split["stop_tick"]=9
    elif fault=="fake_end": ports["stop_ms"]=.9
    elif fault=="fake_aggregate": data["port_stats"][1582,0,2]+=.1
    elif fault=="fake_area": data["port_sources"]["delivered"][0,1582,0,2]+=.1
    elif fault=="fake_raw": data["port_sources"]["arrivals"][0,1582,0,0]+=1
    elif fault=="fake_roles": split["delivered_sources"]=tuple(reversed(split["delivered_sources"]))
    elif fault=="fake_gross": split["graph_positive_contacts"]+=1
    elif fault=="fake_channels": ports["ports"]=tuple(reversed(ports["ports"]))
    elif fault=="fake_units": ports["measured_EPSC_IPSC"]=True
    elif fault=="fake_mask":
        x = data["port_stats"]
        data["port_stats"]=np.ma.array(x,mask=np.zeros_like(x,dtype=bool))
        data["port_stats"].mask[1582,0,2]=True
    elif fault.startswith("missing_"):
        del r[fault.removeprefix("missing_")]
    else:
        raise AssertionError(fault)


@pytest.mark.parametrize("fault",[
    "boundary_swap","wrong_seed","wrong_model","wrong_mode","wrong_status",
    "wrong_full_duration","wrong_time_step","wrong_exchange_step","wrong_solver",
    "wrong_terminal_window","wrong_dose","wrong_clock_start","wrong_clock_stop",
    "wrong_clock_count","wrong_clock_check","wrong_topology","wrong_scaffold",
    "wrong_address_total","wrong_core_total","wrong_path_total","wrong_structure_seed",
    "wrong_profile","wrong_disease_status","animals","biology","wrong_support_flag",
    "wrong_behavior","fake_start","fake_split_start","fake_split_end","fake_end",
    "fake_aggregate","fake_area","fake_raw","fake_roles","fake_gross","fake_channels",
    "fake_units","fake_mask","missing_seed","missing_model_id","missing_command_clock",
    "missing_population_spike_counts","missing_port_observation","missing_n_spikes",
    "missing_terminal_window","missing_spike_sha256","missing_numerics"])
def test_invalid_return_cannot_reach_the_next_state(monkeypatch, original, fault):
    calls=[]
    def corrupt(*args,**kw):
        calls.append(args[1].name)
        if len(calls)>1:
            pytest.fail("first corrupted record was passed to downstream computation")
        row,dose=copy.deepcopy(original)
        alter(fault,row,dose)
        return row,dose
    monkeypatch.setattr(engine,"_run_state",corrupt)
    with pytest.raises((ValueError,RuntimeError,FloatingPointError)):
        exchange()
    assert calls==["DD"]


@pytest.mark.parametrize("fault",["boundary_swap","wrong_seed","fake_area","wrong_time_step"])
@pytest.mark.parametrize("target",["DU","all"])
def test_consensus_of_four_mislabelled_arms_is_insufficient(monkeypatch,original,fault,target):
    def corrupt(manifest,state,**kw):
        row,dose=copy.deepcopy(original)
        if target=="all" or state.name==target:
            alter(fault,row,dose)
        return row,dose
    monkeypatch.setattr(engine,"_run_state",corrupt)
    with pytest.raises((ValueError,RuntimeError,FloatingPointError)):
        exchange()
