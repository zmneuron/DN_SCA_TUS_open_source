"""Fault injections for the frozen cross-version evidence reader."""
from copy import deepcopy

import numpy as np
import pytest

from scripts.research import check_network_inventory as audit


@pytest.mark.parametrize("key,j", [("stats",0),("stats",5),("arrivals",0),("delivered",3)])
def test_counts_are_not_rounded(key,j):
    v = np.ones((2,7))
    bad = v.copy()
    bad[1,j] = np.nextafter(1.,2.)
    with pytest.raises(ValueError):
        audit.compare_array("short",key,v,bad)


@pytest.mark.parametrize("first,other",[(0.,-0.),(0.,5e-324),(1.,np.nan),(np.inf,np.inf),
                                         (1.,1.00000000011),(1e-36,-1e-36)])
def test_finite_and_presence(first,other):
    with pytest.raises(ValueError):
        audit.compare_array("short","isi_cv",np.array([first]),np.array([other]))


def test_roundoff_annotated():
    v = np.array([0.,1.,np.nan,6.])
    known = v.copy()
    known[1] = np.nextafter(1.,2.)
    row = audit.compare_array("short","isi_cv",v,known)
    assert row["changed_words"]==1 and row["missing"]==1 and row["max_scaled"]>0.
    with pytest.raises(ValueError):
        audit.compare_array("backend","fp",v,known)


def test_nested_float_and_digest():
    old = dict(clock={"ticks":1},values=[1.,None],archive_sha256="a")
    new = dict(clock={"ticks":1},values=[np.nextafter(1.,2.).item(),None],archive_sha256="b",other=0)
    changed,added = [],set()
    assert audit.fields(old,new,"sample",changed,added)==4
    assert added=={"other"} and len(changed)==2
    for field,value in (("clock",{"ticks":True}),("clock",{}),("values",[1.,0.]),("values",[1.])):
        bad = deepcopy(new)
        bad[field] = value
        with pytest.raises(ValueError):
            audit.fields(old,bad,"sample",[],set())


@pytest.mark.parametrize("field",["contacts","source_spikes","weight_nS","path","used_edges","pending"])
def test_flow_tamper(field):
    p = next(r for r in audit.table(audit.OCCUPANCY/"periods.csv") if audit.category(r)=="intact_5s")
    rr = {int(r["pid"]):r for r in audit.table(audit.OCCUPANCY/"paths.csv") if audit.key(r)==audit.key(p)}
    inv = audit.read(audit.NEW/"backend_inventory.json")
    audit.check_period(p,rr,{},{},inv)
    rr[0][field] = "unexpected" if field=="path" else "999999999"
    with pytest.raises(ValueError):
        audit.check_period(p,rr,{},{},inv)
