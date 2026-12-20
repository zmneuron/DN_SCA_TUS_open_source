"""Half-open windows retain the declared integer picoseconds at long absolute times."""
import csv
from decimal import Decimal
from fractions import Fraction as Q
from hashlib import sha256

import numpy as np
import pytest

from dn_sca_tus.full_network import load_current_waveform, make_synthetic_waveform, replay_current
from dn_sca_tus.full_network.cohort import Animal,Cohort,Sample
from dn_sca_tus.full_network.replay import WAVEFORM_COLUMNS, _ps

PS=10**9


@pytest.mark.parametrize("base",[4200000,-4200000,8000000,-8000000])
@pytest.mark.parametrize("extra",[1,3,5,7,9,12,17,28,32])
def test_exact_clock_never_contributes_a_future_sample(base,extra):
    start=base*PS+extra
    assert _ps(start/PS,"start")==start
    for future in [-100.,100.]:
        w=make_synthetic_waveform([0.,0.,0.,0.,future],sample_interval_ms=.03,
                                  receptor="EPSC",holding_mV=-60.,start_ms=start/PS)
        r=replay_current(w,start_ms=(start+20000000)/PS,dt_ms=.1,duration_ms=.1)
        assert r.mean_current_pA.tolist()==[0.] and r.charge_pA_ms==0.


@pytest.mark.parametrize("v",[8388608.000000001,-8388608.000000001,1.e8,-1.e8,
                              Q(4200000)+Q(1,2*PS),Q(4200000)+Q(51,100*PS),
                              Q(4200000)+Q(49,100*PS)])
def test_ambiguous_or_changed_integer_clock_must_fail(v):
    with pytest.raises(ValueError):
        _ps(v,"time")


def test_float_roundoff_is_not_necessarily_a_clock_change():
    assert _ps(.1+.2,"span")==300000000
    assert _ps(np.int64(1000),"span")==1000*PS
    assert _ps(4200000.000000005,"start")==4200000*PS+5
    assert _ps(Q(4200000)+Q(5,PS),"time")==4200000*PS+5


def csv_source(tmp_path,start,delta,*,registered=False,shift=Decimal(0)):
    path=tmp_path/"trace.csv"
    label,prep=("engineering","terminal_slice") if registered else ("synthetic","synthetic")
    step=Decimal(".03")
    with path.open("x",newline="") as f:
        w=csv.writer(f)
        w.writerow(WAVEFORM_COLUMNS)
        for i,v in enumerate([0.,0.,0.,0.,100.]):
            w.writerow(["m","cell","r","EPSC","D_sham","train",label,prep,"confirmed",
                        "voltage_clamp",-63.,"outward_positive",start+shift,start+step*5+shift,
                        step,start+step*i+(delta if i==1 else 0),v])
    if registered:
        sample=Sample("s","m","synaptic_current",prep,sha256(path.read_bytes()).hexdigest(),
                      "confirmed",label,"cell","EPSC")
        r=Cohort((Animal("m","l","train","D_sham","b"),),label).register([sample])
        return load_current_waveform(path,registry=r,sample_id="s")
    return load_current_waveform(path,animal_splits={"m":"train"})


@pytest.mark.parametrize("base",["0","4200000.000000003","-4200000.000000003"])
@pytest.mark.parametrize("delta",["0","1e-9","-1e-9","1.0000000001e-9","-1.0000000001e-9","1.4e-9"])
@pytest.mark.parametrize("registered",[True,False])
def test_csv_time_tolerance_is_absolute_on_declared_decimals(tmp_path,base,delta,registered):
    t=Decimal(base)
    if abs(Decimal(delta))>Decimal("1.e-9"):
        with pytest.raises(ValueError):
            csv_source(tmp_path,t,Decimal(delta),registered=registered)
    else:
        w=csv_source(tmp_path,t,Decimal(delta),registered=registered)
        r=replay_current(w,start_ms=float(t+Decimal(".02")),dt_ms=.1,duration_ms=.1)
        assert r.mean_current_pA.tolist()==[0.] and r.receipt()["original_rebinned"]==registered


@pytest.mark.parametrize("shift",[".0000000005",".00000000049","-.00000000049"])
def test_csv_declaration_cannot_change_nearest_ps(tmp_path,shift):
    with pytest.raises(ValueError):
        csv_source(tmp_path,Decimal("4200000"),Decimal(0),shift=Decimal(shift))


@pytest.mark.parametrize("base",[0,4200000,-4200000])
def test_adjacent_windows_agree_with_joint_replay_for_all_declared_phases(base):
    for k in range(65):
        start=base*PS+k
        w=make_synthetic_waveform([0.,0.,0.,0.,100.,-20.,40.,20.],sample_interval_ms=.03,
                                  receptor="EPSC",holding_mV=-60.,start_ms=start/PS)
        def take(dt,count):
            return replay_current(w,start_ms=(start+dt)/PS,dt_ms=.1,duration_ms=count/10)
        a,b,c=take(20000000,1),take(120000000,1),take(20000000,2)
        assert c.mean_current_pA.tolist()==[0.,38.]
        assert a.mean_current_pA.tobytes()+b.mean_current_pA.tobytes()==c.mean_current_pA.tobytes()
