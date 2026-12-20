import copy
import numpy as np
import pytest

from dn_sca_tus.full_network.refinement import direction_screen, matched_refinement


def inputs():
    data = {}
    for method, sign in (("a",1), ("b",-1)):
        for dt in (.1,.05,.025):
            rows = {s:{"isi_cv":np.array([1., 2., 3.])} for s in ("DD","UD","DU","UU")}
            rows["UD"]["isi_cv"] += sign * dt
            if dt == .025:
                rows["DU"]["isi_cv"][0 if method=="a" else 1] = np.nan
            data[method,dt] = rows
    return data, {"total":np.arange(3),"part":np.arange(2)}


@pytest.mark.parametrize("values,expected", [
    ([None,None,None],"not_estimable"),([None, 0., 1.],"not_estimable"),
    ([0., 0., 0.],"all_zero"),([0.,1.,1.],"touches_zero"),
    ([-1.,1.,0.],"sign_reversal"),([1.,3.,9.],"same_sign_only"),
])
def test_no_unearned_convergence(values,expected):
    assert direction_screen(values) == expected


def test_joint_mask_and_empty_denominator():
    obs, status = matched_refinement(*inputs())
    all_common = [r for r in obs if r["population"]=="total" and r["scope"]=="joint"]
    assert len(all_common)==6 and all(r["n_common"]==1 for r in all_common)
    assert all(r["DD"] == 3. for r in all_common)
    for r in status:
        assert not r["convergence_established"]
        if r["contrast"] != "delta_input":
            continue
        if r["scope"]=="joint":
            assert r["direction"]==("sign_reversal" if r["population"]=="total" else "not_estimable")
        else:
            assert r["direction"]=="same_sign_only"


@pytest.mark.parametrize("fault",["solver","nonfinite","mask","state","duplicate","shape","offgrid"])
def test_fail_if_grid_or_roster_changes(fault):
    grid,groups=copy.deepcopy(inputs())
    if fault=="solver":
        del grid["a",.05]
    elif fault=="nonfinite":
        grid["a",.05]["DD"]["isi_cv"][0]=np.inf
    elif fault=="mask":
        grid["a",.05]["DD"]["isi_cv"]=np.ma.masked_all(3)
    elif fault=="state":
        del grid["a",.05]["DU"]
    elif fault=="duplicate":
        groups["part"]=np.array([0,0])
    elif fault=="shape":
        grid["a",.05]["UD"]["isi_cv"]=np.ones(4)
    elif fault=="offgrid":
        for key in ("a","b"):
            grid[key,.01]=grid.pop((key,.025))
    with pytest.raises(ValueError):
        matched_refinement(grid,groups)
