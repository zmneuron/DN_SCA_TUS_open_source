"""Support depends on the longest fully observable interval on a discrete grid."""
from fractions import Fraction
import math

import numpy as np
import pytest

from dn_sca_tus.full_network import (
    AcousticExposure, NetworkState, build_default_manifest, cell_endpoints, four_network_exchange_raw,
)
from dn_sca_tus.full_network.endpoints import STATES, decompose_cells
from scripts.research import network_rescore, check_network_population

METRICS = ("long_pause_fraction","long_pause_time_fraction")


def ms(t, h):
    return float(t * Fraction(str(h)))


@pytest.mark.parametrize("implementation", ["cell","rescore","population"])
@pytest.mark.parametrize("h", [.1,.05,.025,.06])
@pytest.mark.parametrize("a", [0,173])
@pytest.mark.parametrize("offset", [0,1,2])
def test_observable_gap_requires_two_observed_endpoints(implementation,h,a,offset):
    limit = int(Fraction(100)//Fraction(str(h)))
    b = a+limit+offset
    # Active endpoints (first possible, last possible), a shorter interval,
    # only one spike, or no spikes. Outside events must not add gaps.
    trains = [[a+1,b], [a+1,b-1], [b], []]
    if a:
        for x in trains:
            x.insert(0,a)
    for x in trains:
        x.append(b+1)
    events = np.array(sorted((t,i) for i,x in enumerate(trains) for t in x), dtype=np.int64)
    if implementation == "cell":
        raw = dict(n_cells=4,spike_times=events[:,0]*h,spike_ids=events[:,1],
                   receipt=dict(dt_ms=h),duration_ms=ms(b+1,h))
        cells = cell_endpoints(raw,ms(a,h),ms(b,h))
        results = decompose_cells(dict.fromkeys(STATES,cells),{"total":np.arange(4)})["total"]
        for k in METRICS:
            r = results[k]["common"]
            assert r["n"] == (2 if offset==2 else 0)
            assert (r["delta_total"]==0 if offset==2 else math.isnan(r["delta_total"]))
    elif implementation == "rescore":
        cells = network_rescore.complete_scores(events,h,ms(a,h),ms(b,h),n=4)
    else:
        matrix = [check_network_population.find_endpoints(x,a,b,h) for x in trains]
        cells = dict(zip(check_network_population.METRICS,np.asarray(matrix).T))
    for k in METRICS:
        expected = [1.,0.,math.nan,math.nan] if offset==2 else [math.nan]*4
        np.testing.assert_array_equal(cells[k],expected)
    assert list(cells["spike_count"]) == [2,2,1,0]


@pytest.mark.parametrize("active", [False,True])
def test_one_tick_public_exchange_includes_ports(active):
    state = NetworkState("base",{}, {})
    arm = NetworkState(
        "probe",{}, {}, "direct_lcn",
        AcousticExposure("direct_lcn",500.,480.,1000.,1.,"Lat_E_L"),
        1e-5, synthetic_opt_in=True,
    ) if active else state
    report, raws = four_network_exchange_raw(build_default_manifest(),
        seed=20261219,dt_ms=.1,exchange_ms=.1,start_ms=.2,duration_ms=.3,
        disease_input=state, tus_input=arm,disease_intrinsic={},tus_intrinsic={},
        readout_population="Lat_E_L", metric="injected_ex_positive_bin_rate_hz",
        record_inputs=True)
    assert report.interaction == 0 and report.delta_intrinsic == 0
    assert report.delta_input == report.delta_total == (10000 if active else 0)
    assert not report.biological_validation and report.animal_count == 0
    for s,r in raws.items():
        receipt = r["receipt"]
        assert receipt["disease_status"] == "unparameterized_neutral"
        assert receipt["behavior"]["incomplete"] and receipt["behavior"]["valid_steps"] == 0
        assert receipt["command_clock"]["native_start_window_tick"] == 2
        assert receipt["command_clock"]["native_end_tick"] == 3
        obs = report.population_readouts[s]["Lat_E_L"]
        ids = r["population_gids"]["Lat_E_L"]
        assert obs["spike_count"] == np.count_nonzero(
            (r["spike_times"]>.2)&np.isin(r["spike_ids"],ids))
        assert obs["ex_positive_bin_rate_hz"] == np.mean(r["port_stats"][ids,0,0])*10000
        assert obs["injected_ex_positive_bin_rate_hz"] == (10000 if s[0]=="U" and active else 0)
        assert obs["n_injected_ex_interval_cv"] == obs["n_ex_interval_mean_ms"] == 0
        assert math.isnan(obs["injected_ex_interval_cv"])
