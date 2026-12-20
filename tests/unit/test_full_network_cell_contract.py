"""Faults that preserve network graph hashes, synaptic counts and public metadata."""
import numpy as np
import pytest
from dn_sca_tus.full_network import build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.contract import verify_backend


@pytest.mark.parametrize("kind",["limb","muscle","label","muscle_name","finite_bias","capacitance",
             "phase","gain","tau","threshold","init","skin_driver","swap_initial","swap_motors",
             "cell_storage","edge_storage","rebound_drive","rebound_motor","near_candidate"])
def test_identity_preserving_graph_damage(kind):
    m=build_default_manifest()
    net=NeuralCircuit(seed=5)
    try:
        mf=net.population_gids("MF_L")[0]
        lat=net.population_gids("Lat_E_L")[0]
        mn=net.population_gids("MN")[-1]
        if kind=="limb":
            net._ip[mf,1]=2
        if kind=="muscle":
            net._ip[mf,2]=2
        if kind=="label":
            net.cells[mn]["limb"]="LH"
        if kind=="muscle_name":
            net.cells[mn]["muscle"]="bogus"
        if kind in ("finite_bias","capacitance","phase","gain","tau","threshold","init"):
            k={"finite_bias":6,"capacitance":0,"phase":12,"gain":11,"tau":7,"threshold":3,"init":10}[kind]
            net._fp[lat,k]=np.nextafter(net._fp[lat,k],np.inf)
        if kind=="skin_driver":
            net._fp[net.population_gids("Skin")[0],11]+=1.
        if kind=="swap_initial":
            net._fp[[lat,lat+1],10]=net._fp[[lat+1,lat],10]
        if kind=="swap_motors":
            net._fp[[mn,mn-1],6]=net._fp[[mn-1,mn],6]
        if kind=="cell_storage":
            net._fp=net._fp.copy()
        if kind=="edge_storage":
            net._edge4=net._edge4.copy()
        if kind=="rebound_drive":
            net._input=net._input.copy()
        if kind=="rebound_motor":
            net._motor=net._motor.copy()
        if kind=="near_candidate":
            net.cells[lat]["candidate_Lat_to_VL"]+=.1
        with pytest.raises(ValueError,match="network contract"):
            verify_backend(m,net,{})
    finally:
        net.close()


@pytest.mark.parametrize("seed",[0,5,20261219,2**64-1])
def test_independent_realization_with_override(seed):
    m=build_default_manifest()
    overrides=dict(Lat_E_L=dict(bias_pA=178.,Vth_mV=-43.,init_mV=-53.,C_pF=110.),
                   MF_L=dict(oscillator_gain_pA=10.),MN=dict(bias_pA=160.))
    net=NeuralCircuit(seed=seed,intrinsic_overrides=overrides)
    try:
        with pytest.raises(ValueError,match="network contract"):
            verify_backend(m,net,{})
        assert verify_backend(m,net,{},intrinsic_overrides=overrides)["verified_cell_fields"]==2576*13
    finally:
        net.close()
