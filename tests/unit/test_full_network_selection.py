"""Contrived identity and leave-one-out checks independent of the observed simulation values."""
import math

import numpy as np
import pytest

from scripts.research import check_network_selection as sel


def test_nested_groups_and_edges():
    d = sel.sets(np.array([2,3,10,11,30,31]), np.array([1,1,1,1,3,6]))
    assert d["below3"].sum()==1 and d["band3_10"].sum()==2 and d["ge31"].sum()==1
    assert d["band11_30"].sum()==2 and d["first400"].sum()==2
    assert d["additional"].sum()==3
    with pytest.raises(ValueError):
        sel.sets(np.array([2]), np.array([3]))


def test_loo_bounds_by_direct_removal():
    values = np.array([[0.,.1,.2,.5],[1.,.9,.6,.7],[.5,.9,.9,.8]])
    out = sel.describe(values)
    per = values @ np.array([1.,-1.,-1.,1.])
    loo = [np.delete(per,i).mean() for i in range(len(per))]
    assert out["loo_min"] == pytest.approx(min(loo))
    assert out["loo_max"] == pytest.approx(max(loo))
    assert out["loo_crosses_or_touches_zero"]
    assert out["positive"] == 2 and out["negative"] == 1
    assert sel.describe(values[:0])["median"] is None
    values[0,0]=math.nan
    assert sel.describe(values)["interaction"] is None


def test_gap_contrast_preserves_complete_support():
    t=[1,4,7,16]
    assert sel.estimates(t,"first",2)==(0.,0.)
    assert sel.estimates(t,"last",2)==pytest.approx((math.sqrt(18)/6,1.))
    assert all(math.isnan(x) for x in sel.estimates(t,"first",10))
