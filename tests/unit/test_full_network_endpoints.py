"""Physiological endpoint contracts. Each gid contributes at most once."""
import math
import json
import numpy as np
import pytest

from dn_sca_tus.full_network import NetworkState, build_default_manifest, four_network_exchange
from dn_sca_tus.full_network.mechanism import _summarize_state


def raw(times,gids=None,n=2,duration=200.):
    return dict(spike_times=np.array(times,dtype=float),spike_ids=np.array(
        [0]*len(times) if gids is None else gids,dtype=int),n_cells=n,duration_ms=duration,
        population_gids={"demo":np.arange(n)},receipt={"dt_ms":.1})


def test_short_window_cannot_support_pause_claim():
    state=_summarize_state(raw([1.,8.,15.],duration=20.))["demo"]
    assert math.isnan(state["long_pause_fraction"])
    assert math.isnan(state["long_pause_time_fraction"])
    assert state["isi_cv"]==0.
    assert state["n_isi_cv"]==1
    assert state["n_long_pause_fraction"]==0
    assert state["n_cells"]==2
    assert state["firing_rate_hz"]==75.
    assert state["active_fraction"]==.5


def test_sample_cv_adjacent_cv2_and_strict_threshold_in_ticks():
    state=_summarize_state(raw([.1,100.1,201.1],duration=250.))["demo"]
    assert state["n_isi_cv"]==1
    assert state["isi_cv"]==pytest.approx(math.sqrt(.5)/100.5)
    assert state["cv2"]==pytest.approx(2./201.)
    assert state["long_pause_fraction"]==.5
    assert state["long_pause_time_fraction"]==pytest.approx(101./201.)
    assert state["n_long_pause_fraction"]==1
    assert state["n_active"]==1
    assert state["n_silent"]==1


def test_pooled_intervals_and_cell_means_differ():
    demo=raw([10.,10.,11.,12.,13.,14.,20.,50.],gids=[0,1,0,0,0,0,1,1])
    group=_summarize_state(demo)["demo"]
    assert group["isi_cv"]==pytest.approx((math.sqrt(200.)/20.)/2.)
    assert group["cv2"]==pytest.approx(.5)
    assert group["n_isi_cv"]==2


def test_reversed_integer_gap_sequence_has_identical_cv_and_cv2():
    # (1,1,14) and its reverse are the same integer-event timing multiset.
    forward = _summarize_state(raw([1.0, 1.1, 1.2, 2.6]))["demo"]
    reverse = _summarize_state(raw([1.0, 2.4, 2.5, 2.6]))["demo"]
    assert forward["isi_cv"] == reverse["isi_cv"]
    assert forward["cv2"] == reverse["cv2"]
    assert forward["isi_cv"] == pytest.approx(1.4072912811497127)


def test_reversed_integer_gap_sequence_has_zero_four_state_interaction():
    from dn_sca_tus.full_network.endpoints import cell_endpoints, decompose_cells
    forward = cell_endpoints(raw([1.0, 1.1, 1.2, 2.6]))
    reverse = cell_endpoints(raw([1.0, 2.4, 2.5, 2.6]))
    states = {"DD": forward, "UD": reverse, "DU": reverse, "UU": forward}
    result = decompose_cells(
        {state: {metric: values[metric] for metric in ("isi_cv", "cv2")}
         for state, values in states.items()},
        {"total": np.arange(2)},
    )
    for metric in ("isi_cv", "cv2"):
        assert result["total"][metric]["all"]["interaction"] == 0.


@pytest.mark.parametrize("times,gids", [([0.],[0]), ([1.,1.],[0,0]), ([201.],[0]),
                                         ([1.02],[0]),([1.],[2]), ([np.nan],[1])])
def test_invalid_neural_events_are_never_silently_dropped(times,gids):
    with pytest.raises(ValueError):
        _summarize_state(raw(times,gids))


def test_state_input_cannot_silently_override_intrinsic_exchange_axis():
    with pytest.raises(ValueError):
        four_network_exchange(build_default_manifest(),disease_input=NetworkState(
            "D",{},{"Lat_E_L":{"bias_pA":180.}}),tus_input=NetworkState("U",{},{}),
            disease_intrinsic={},tus_intrinsic={},duration_ms=1.)


def test_null_exchange_and_missing_common_set():
    r=four_network_exchange(build_default_manifest(),disease_input=NetworkState("D",{},{}),
                            tus_input=NetworkState("U",{},{}),disease_intrinsic={},tus_intrinsic={},
                            duration_ms=1.,metric="isi_cv")
    payload=r.to_dict()
    json.dumps(payload,allow_nan=False)
    for pop in ("total","Lat_E_L","Lat_I_local_L","Lat_I_NO_L","IO_L","PC_L"):
        group=payload["decompositions"][pop]
        assert group["spike_count"]["all"]["interaction"]==0.
        assert group["isi_cv"]["common"]["n"]==0
        assert group["isi_cv"]["common"]["interaction"] is None
        assert group["isi_cv"]["all"]["delta_total"] is None
        assert group["long_pause_fraction"]["common"]["n"]==0
    assert payload["state_receipts"]["DD"]["spike_sha256"]==payload["state_receipts"]["UU"]["spike_sha256"]


def test_per_metric_intersection_changes_denominator_and_contrasts():
    from dn_sca_tus.full_network.endpoints import decompose_cells
    values=dict(DD=[1.,3.,np.nan],UD=[4.,np.nan,2.],DU=[1.,2.,3.],UU=[2.,3.,4.])
    out=decompose_cells({k:{"isi_cv":np.asarray(v)} for k,v in values.items()},
                        {"total":np.arange(3)})["total"]["isi_cv"]
    assert out["common"]["n"]==1
    assert out["all"]["n"]==dict(DD=2,UD=2,DU=3,UU=3)
    assert out["all"]["delta_input"]==1.
    assert out["common"]["delta_input"]==3.
    assert out["common"]["delta_total"]==1.
    assert out["common"]["interaction"]==-2.


def test_missing_only_invalidates_contrasts_that_need_the_state():
    from dn_sca_tus.full_network.endpoints import effects
    out=effects({"DD":1.,"UD":float("nan"),"DU":3.,"UU":1.5})
    assert out["delta_intrinsic"]==2.
    assert out["delta_total"]==.5
    assert math.isnan(out["interaction"])
    assert math.isnan(out["delta_input"])
