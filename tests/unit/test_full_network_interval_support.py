"""A matched set for one solver step need not be the set for the entire grid."""
import json

import numpy as np
import pytest

from dn_sca_tus.full_network import NetworkState, build_default_manifest, four_network_exchange
from dn_sca_tus.full_network.endpoints import STATES, decompose_cells
import dn_sca_tus.full_network.mechanism as mechanism


def grid():
    rows = {}
    groups = {"total":np.arange(4), "A":np.array([0,1,2]), "B":np.array([3])}
    for name in ("a","b"):
        for dt in (.1,.05,.025):
            values = {}
            for s in STATES:
                n = np.array([3,11,31,2])
                v = np.array([.9,.1,.2,np.nan]) if s=="DD" else np.array([.1,.2,.3,np.nan])
                if (name,dt,s)==("b",.025,"DU"):
                    n[1]=2
                    v[1]=np.nan
                values[s] = {"spike_count":n, "isi_cv":v, "cv2":v.copy()}
            rows[name,dt]=values
    return rows, groups


def support(*a):
    from dn_sca_tus.full_network import interval_support
    return interval_support(*a)


def test_support_tracks_disjoint_masks_counts_and_sensitivity():
    rows, groups = grid()
    result = support(rows,groups)
    json.dumps(result,allow_nan=False)
    assert result["scope"]=="across_settings_and_states"
    assert not result["metadata_verified"] and not result["biological_validation"]
    assert result["event_time_basis"] == "integer_neural_ticks"
    assert result["event_level_direction_certified"] == {"isi_cv": False, "cv2": False}
    a = result["populations"]["A"]
    assert [a["levels"][str(t)]["n_common"] for t in (3,11,31)] == [2,1,1]
    assert a["levels"]["3"]["available_by_state"]==dict(DD=3,UD=3,DU=2,UU=3)
    assert a["screens"]["isi_cv"]["interaction"]["threshold_reversal_in_any_setting"]
    assert not a["screens"]["isi_cv"]["interaction"]["setting_reversal_at_any_threshold"]
    assert a["levels"]["3"]["settings"][0]["isi_cv"]["interaction"]==pytest.approx(.35)
    assert a["levels"]["11"]["settings"][0]["isi_cv"]["interaction"]==pytest.approx(-.1)
    empty = result["populations"]["B"]
    assert empty["levels"]["3"]["n_common"]==0
    assert empty["levels"]["3"]["settings"][0]["isi_cv"]["interaction"] is None
    assert empty["screens"]["cv2"]["delta_total"]["has_missing"]


def test_single_setting_support_is_local_and_never_drops_real_zero():
    rows,groups = grid()
    d = rows["a",.1]
    for s in STATES:
        d[s]["isi_cv"][:3] = 0.
        d[s]["cv2"][:3] = 0.
    report = support({("a",.1):d},groups)
    assert report["scope"]=="within_one_setting"
    level=report["populations"]["A"]["levels"]["3"]
    assert level["n_common"]==3
    assert level["settings"][0]["isi_cv"]["interaction"]==0.
    assert not report["populations"]["A"]["screens"]["isi_cv"]["interaction"]["has_missing"]


@pytest.mark.parametrize("fault",["missing_state","missing_step","nonintegral","negative","nan","undefined_zero",
                                  "infinite","invalid_cv2","extra_group","gids","swap","duplicate","masked",
                                  "reversed_steps","invalid_metric","too_large_cv","negative_cv","invalid_key"])
def test_invalid_support_is_rejected(fault):
    rows,groups = grid()
    row=rows["a",.1]["DD"]
    if fault=="missing_state": del rows["a",.05]["UU"]
    elif fault=="missing_step": del rows["b",.025]
    elif fault=="nonintegral": row["spike_count"]=row["spike_count"]+.5
    elif fault=="negative": row["spike_count"][3]=-1
    elif fault=="nan": row["isi_cv"][0]=np.nan
    elif fault=="undefined_zero": row["cv2"][3]=0
    elif fault=="infinite": row["isi_cv"][2]=np.inf
    elif fault=="invalid_cv2": row["cv2"][0]=2.
    elif fault=="extra_group": groups["other"]=groups["A"]
    elif fault=="gids": groups["total"]=np.arange(1,5)
    elif fault=="swap": groups["A"]=np.array([1,0,2])
    elif fault=="duplicate": groups["A"]=np.array([0,1,1])
    elif fault=="masked": row["cv2"]=np.ma.masked_array(row["cv2"])
    elif fault=="reversed_steps":
        for m in ("a","b"): rows[m,.02]=rows.pop((m,.025))
    elif fault=="invalid_metric": del row["cv2"]
    elif fault=="too_large_cv": row["isi_cv"][0]=1.51
    elif fault=="negative_cv": row["isi_cv"][0]=-.1
    elif fault=="invalid_key": rows[("bad",False)]=rows.pop(("a",.1))
    with pytest.raises(ValueError):
        support(rows,groups)


def test_same_denominator_and_different_cells_is_detected():
    values = dict(DD=[1.,2.,np.nan],UD=[np.nan,2.,3.],DU=[1.,np.nan,3.],UU=[np.nan,1.,2.])
    out=decompose_cells({s:{"isi_cv":np.array(v)} for s,v in values.items()},
                        {"total":np.arange(3)})
    info=mechanism.describe_readout(out, "total", "isi_cv", "all", 3)
    assert info["n_common"]==0
    assert not info["same_available_gids"]
    assert info["state_denominators"]==dict.fromkeys(STATES,2)
    assert not info["comparable_as_same_cells"]


def run(**kwargs):
    return four_network_exchange(build_default_manifest(),disease_input=NetworkState("D",{},{}),
          tus_input=NetworkState("U",{},{}), disease_intrinsic={},tus_intrinsic={},
          seed=37,metric="isi_cv",duration_ms=1.,record_inputs=False,**kwargs)


@pytest.mark.parametrize("kwargs",[{"readout_population":"typo"},{"readout_sample":""},
                                     {"readout_population":True},{"readout_sample":"paired"}])
def test_bad_selection_never_starts_runner(monkeypatch,kwargs):
    def boom(*args,**kwargs):
        pytest.fail("invalid readout reached simulation")
    monkeypatch.setattr(mechanism,"_run_state",boom)
    with pytest.raises(ValueError):
        run(**kwargs)


@pytest.mark.parametrize("sample",[None,"all"])
def test_receipt_exposes_selected_population_and_missingness(sample):
    out=run(readout_population="Lat_E_L",**({"readout_sample":sample} if sample else {})).to_dict()
    json.dumps(out,allow_nan=False)
    meta=out["readout_scope"]
    assert meta["population"]=="Lat_E_L" and meta["n_cells"]==225
    assert meta["sample"]==(sample or "common") and meta["n_common"]==0
    assert meta["event_time_basis"] == "integer_neural_ticks"
    assert not meta["event_level_direction_certified"]
    assert meta["direction_rule"] == "represented_binary64_only"
    assert all(v is None for v in out["readouts"].values()) and out["interaction"] is None
    assert out["interval_support"]["scope"]=="within_one_setting"
    assert not meta["comparable_as_same_cells"]


def test_late_archive_only_early_eligible_lat_unit_includes_right_edge():
    from dn_sca_tus.full_network import cell_endpoints
    # GID 1679 in the exponential_midpoint, h=.1, UU registry. Only its in-window spikes.
    raw=dict(spike_times=np.array([426.3,468.8,500.0]),spike_ids=np.array([0,0,0]),
             receipt={"dt_ms":.1},duration_ms=5000.,n_cells=1)
    complete=cell_endpoints(raw,100.,500.)
    truncated=cell_endpoints(raw,100.,499.9)
    assert complete["spike_count"][0]==3 and truncated["spike_count"][0]==2
    assert complete["isi_cv"][0]==pytest.approx(abs(425-312)*2**.5/(425+312))
    assert np.isnan(truncated["isi_cv"][0])


def test_only_nan_matches_null_in_archived_readout():
    from scripts.research.check_network_support_interface import scalar_for_json
    from scripts.research.network_spike_support import compare_optional
    assert scalar_for_json(float("nan")) is None
    assert scalar_for_json(0.) == 0.
    with pytest.raises(ValueError):
        scalar_for_json(float("-inf"))
    with pytest.raises(ValueError):
        compare_optional(scalar_for_json(0.),None)
    with pytest.raises(ValueError):
        compare_optional(scalar_for_json(np.nan),0.)
