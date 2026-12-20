"""Independent unit examples for the MF source and relay analysis."""
import numpy as np
import pytest

from scripts.research import check_network_mf_switches as check, audit_network_mf_switches as run


def test_design_is_complete_and_eight_old_cells_are_not_simulated(tmp_path):
    design,cells=run.prepare()
    assert len(design)==32 and len(cells)==24 and len(set(cells))==24
    for bits in check.ANCHORS:
        with pytest.raises(ValueError):
            run.simulate(tmp_path,"rest",bits)
    assert run.overrides("0000")=={n:0. for n in ("mossy_fibers_to_purkinje","MF_to_Granule",
                                                 "Granule_to_PC","Basket_to_PC","Stellate_to_PC")}
    assert not list(tmp_path.iterdir())


def test_factorials_and_missing():
    terms=list(check.ordered_terms())
    assert len(terms)==66
    values={}
    for bits in check.CELLS:
        a,b,c,d=map(int,bits)
        values[bits]=9+3*a+4*b+2*c-d+5*a*b-2*c*d+a*b*c*d
    out={pattern:check.difference(values,w) for _,pattern,w in terms}
    assert (out["****"],out["**11"],out["11**"],out["*111"],out["11(00,11)"])==(1,6,-1,9,0)
    assert all(sum(w.values())==0 for _,_,w in terms)
    assert check.difference({"0":1,"1":None},{"0":-1,"1":1}) is None


def test_detached_granule_direct_stepping():
    params=np.zeros((2,13))
    params[:,:7]=[[80.,8.,-70.,-50.,-62.,2.,172.],[80.,8.,-70.,-50.,-62.,2.,184.]]
    params[:,10]=[-60.,-50.01]
    ref,_,_=check.detached_granule(params,np.arange(2),2000)
    events=[]
    v=params[:,10].copy()
    blocked=[0,0]
    for k in range(1,2001):
        for j in range(2):
            if blocked[j]:
                blocked[j]-=1
            else:
                v[j]+=.1*(8.*(-70.-v[j])+params[j,6])/80.
                if v[j]>=-50.:
                    events.append([k,j])
                    v[j]=-62.
                    blocked[j]=20
    assert np.array_equal(ref,events)


def test_reject_one_hidden_spike_mismatch_across_version():
    keys=("MF_L","Ia","Skin","Golgi_L","outside_relays",*check.GRAN)
    z={(drive,b):dict.fromkeys(keys,"synthetic") for drive in check.DRIVES for b in check.CELLS}
    assert check.verify_bridge(z,[])
    z["driven","1100"]["outside_relays"]="another"
    assert not check.verify_bridge(z,[])
