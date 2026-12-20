"""Clock-aligned synthetic motor outputs. Never infer a behavioral outcome."""
from hashlib import sha256
import numpy as np
import pytest
from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend.neural import NeuralCircuit


def command(t):
    on=float(1<=round(t*10)%10<4)
    return np.zeros(4),on,np.full((4,4),on),np.full(4,on)


@pytest.mark.parametrize("channel,invalid",[(0,[0.,0.,True,0.]),(1,True),(1,-.001),
     (2,np.full((4,4),-.1)),(2,np.ones((4,4),dtype=bool)),(3,np.full(4,1.2)),(4,[0.,1.,-1.1,0.]),
     (4,np.array(["0","0","0","0"]))])
def test_strict_external_command_domain(channel,invalid):
    net=NeuralCircuit(seed=5)
    try:
        args=[*command(0.),np.zeros(4)]
        args[channel]=invalid
        with pytest.raises(ValueError):
            net.advance(*args)
        assert net.time_ms==0.
    finally:
        net.close()


def test_zero_command_expanded_identity():
    a,b=(FullNetworkRunner(build_default_manifest(),seed=5,exchange_ms=exchange).run(
        "H_sham",duration_ms=10.) for exchange in (.5,1.))
    assert a.external_input_sha256!=b.external_input_sha256
    assert a.command_clock["expanded_sha256"]==b.command_clock["expanded_sha256"]==sha256(bytes(100*29*8)).hexdigest()
    assert a.spike_sha256==b.spike_sha256


def test_sampling_schedule_and_counts_at_block_boundaries():
    records=[]
    for block,mode in ((.1,"exchange_hold"),(.5,"neural_step"),(.5,"exchange_hold")):
        calls=[]
        def provider(t):
            calls.append(t)
            return command(t)
        runner=FullNetworkRunner(build_default_manifest(),seed=5,exchange_ms=block)
        receipt,raw=runner.run_raw("D_sham",duration_ms=20.,input_provider=provider,
                                   input_sampling=mode,record_motor=True)
        n=round(20./block)
        assert len(calls)==receipt.command_clock["provider_calls"]==(n if mode=="exchange_hold" else 200)
        assert raw["motor_units"].shape==(n,4,4,8)
        assert np.array_equal(raw["motor_pools"],raw["motor_units"].sum(axis=-1))
        assert raw["motor_units"].sum()==receipt.population_spike_counts["MN"]
        assert receipt.motor_output["body_connected"] is False
        assert receipt.behavior["incomplete"] and receipt.behavior["valid_steps"]==0
        # Regression from the first failed diagnostic. The held-input negative
        # control never samples the pulse. Preserve its truly empty MN raster.
        expected = 0 if block==.5 and mode=="exchange_hold" else 30
        assert raw["motor_units"].sum()==expected
        records.append((receipt,raw))
    (a,aa),(b,bb),(c,cc)=records
    assert a.command_clock["engagement_integral_ms"]==pytest.approx(6)
    assert c.command_clock["engagement_integral_ms"]==0.
    assert a.command_clock["expanded_sha256"]==b.command_clock["expanded_sha256"]!=c.command_clock["expanded_sha256"]
    assert a.spike_sha256==b.spike_sha256!=c.spike_sha256
    assert np.array_equal(aa["motor_units"].reshape(40,5,4,4,8).sum(axis=1),bb["motor_units"])


@pytest.mark.parametrize("bad",[dict(input_sampling="trial"),dict(record_motor=1),
                                  dict(input_provider=lambda t:(np.zeros(4),0.,np.zeros(3)))])
def test_invalid_clock_requests_fail_before_output(tmp_path,bad):
    path=tmp_path/"result.json"
    with pytest.raises(ValueError):
        FullNetworkRunner(build_default_manifest()).run("D_sham",duration_ms=.5,output=path,**bad)
    assert not path.exists()


def test_native_counter_corruption_stops_output(monkeypatch,tmp_path):
    original=NeuralCircuit.advance
    def wrong(net,*args,**kw):
        counts=original(net,*args,**kw)
        counts[2,1]+=1
        return counts
    monkeypatch.setattr(NeuralCircuit,"advance",wrong)
    output=tmp_path/"untrusted.json"
    with pytest.raises(RuntimeError,match="motor"):
        FullNetworkRunner(build_default_manifest()).run("D_sham",duration_ms=.5,output=output)
    assert not output.exists()


@pytest.mark.parametrize("extra",[0,1,2,5])
def test_motor_handoff_has_a_completed_block_latency(extra):
    from dn_sca_tus.full_network.motor import causal_motor_handoff
    units=np.arange(1,4*128+1,dtype=int).reshape(4,4,4,8)
    used,waiting=causal_motor_handoff(units,block_ms=.5,additional_delay_ms=.5*extra)
    assert np.array_equal(used.sum(axis=0)+waiting.sum(axis=0),units.sum(axis=0))
    for i in range(4):
        if i<=extra:
            assert not used[i].any()
        else:
            assert np.array_equal(used[i],units[i-1-extra])
    assert np.array_equal(waiting,units[max(0,3-extra):])


@pytest.mark.parametrize("delay",[False,.09,-1.,np.inf])
def test_no_implicit_delay_rounding(delay):
    from dn_sca_tus.full_network.motor import causal_motor_handoff
    with pytest.raises(ValueError):
        causal_motor_handoff(np.zeros((4,4,4,8),dtype=int),block_ms=.5,additional_delay_ms=delay)


def test_motor_unit_exchange_with_identical_pool_sum_cannot_pass(monkeypatch):
    original=NeuralCircuit.recent_motor_unit_counts.fget
    def swap(net):
        unit=original(net)
        return np.roll(unit,1,axis=-1)
    monkeypatch.setattr(NeuralCircuit,"recent_motor_unit_counts",property(swap))
    with pytest.raises(RuntimeError,match="GID"):
        FullNetworkRunner(build_default_manifest(),seed=5).run(
            "H_sham",duration_ms=20.,input_sampling="neural_step",input_provider=command)


def test_default_samples_each_neural_step_for_a_changing_source():
    runner=FullNetworkRunner(build_default_manifest(),seed=5,exchange_ms=.5)
    implicit=runner.run("D_sham",duration_ms=20.,input_provider=command)
    fine=runner.run("D_sham",duration_ms=20.,input_sampling="neural_step",input_provider=command)
    assert implicit.command_clock["sampling"]=="neural_step"
    assert implicit.command_clock["provider_calls"]==200
    assert implicit.spike_sha256==fine.spike_sha256
    assert implicit.motor_output==fine.motor_output
