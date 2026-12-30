import pytest
from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest


@pytest.mark.parametrize("gain", [0., 1e-5])
@pytest.mark.parametrize("exchange", [.1, .5, 1., 2.])
def test_gate_fraction_and_effective_blocks_have_distinct_units(exchange, gain):
    runner=FullNetworkRunner(build_default_manifest(),exchange_ms=exchange)
    exposure=AcousticExposure("direct_lcn",500.,480.,1000.,.5,"Lat_E_L",2.,6.)
    r,raw=runner.run_raw("D_TUS",duration_ms=8.,exposure=exposure,tus_gain_nS_per_pa=gain,
                         synthetic_opt_in=True)
    assert r.tus_active_fraction==r.tus_active_time_fraction==.25
    assert raw["active_tus_fraction"]==.25
    assert r.tus_effective_blocks==2./exchange
    assert r.exposure_delivery["on_ms"]==2.
    assert r.exposure_delivery["positive_drive_time_fraction"]==(.25 if gain else 0.)
    assert r.exposure_delivery["positive_drive_blocks"]==(r.tus_active_blocks if gain else 0)
    assert r.exposure_delivery["timing_schema"]=="gate-and-scheduled-drive/3"
    assert r.exposure_delivery["completed_blocks"]==int(8./exchange)
    assert r.exposure_delivery["complete_block_sequence"] is True
