"""A finite burst starts at its declared onset, without anticipatory delivery."""
from dataclasses import replace

import pytest
from dn_sca_tus.full_network import AcousticExposure,FullNetworkRunner,build_default_manifest,pulse_overlap_fraction
from scripts.research.audit_network_delivery import trial


def pulse():
    return AcousticExposure("direct_lcn",500.,480.,1000.,.25,"Lat_E_L",onset_ms=.37,stop_ms=1.44)


def test_non_aligned_window_is_phase_locked_to_onset():
    exp=pulse()
    for time,ref in ((0.,0.),(.3,.3),(.4,1.),(.6,.2),(1.,0.),(1.3,.3),(1.4,.4),(1.5,0.)):
        assert pulse_overlap_fraction(time,.1,exp)==pytest.approx(ref,abs=1e-13)
    assert pulse_overlap_fraction(0.,2.,exp)==pytest.approx(.16)


def test_arbitrary_overlaps_are_conservative_and_not_sent_early():
    trials=[trial(block,pulse(),1.e-5,duration=2.) for block in (.1,.5,1.,2.)]
    assert all(item["passed"] for item in trials)
    assert all(item["observed_gid0"]==trials[0]["observed_gid0"] for item in trials)
    receipt=FullNetworkRunner(build_default_manifest()).run("H_TUS",duration_ms=2.,exposure=pulse(),
                                                          tus_gain_nS_per_pa=1.e-5,
                                                          synthetic_opt_in=True)
    info=receipt.exposure_delivery
    assert info["first_arrival_tick"]==4
    assert info["last_arrival_tick"]==15
    assert info["scheduled_peak_sum_nS_per_cell"]==pytest.approx(.0032)
    assert info["on_ms"]==pytest.approx(.32)
    assert info["pending_events_per_cell"]==0


@pytest.mark.parametrize("start,stop", [(-.1,1.),(.1,.1),(3.,4.),(.5,3.),(False,1.),(1.,float("nan"))])
def test_invalid_gate_cannot_generate_mislabeled_exposure(start,stop):
    with pytest.raises(ValueError):
        FullNetworkRunner(build_default_manifest()).run(
            "H_TUS",duration_ms=2.,exposure=replace(pulse(),onset_ms=start,stop_ms=stop))
