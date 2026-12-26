"""Synthetic acquisition gates. One valid integer lattice per declared channel."""
from dataclasses import replace
from decimal import Decimal, Inexact, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_UP, localcontext
from fractions import Fraction
import json

import pytest

from dn_sca_tus.full_network import clamp, conditional
from dn_sca_tus.full_network.measurements import SpikePolicy, _spike_metrics, acquisition_samples
from scripts.research.audit_network_clamp import fixture as sampled_fixture, make_rule
from scripts.research.audit_network_conditional import fixture as summary_fixture


def policy(**changes):
    return replace(SpikePolicy("synthetic","Lat","left","glutamatergic","cell_attached",
                               33.,35.,0.,1000.,"b"*64,20000.), **changes)


@pytest.mark.parametrize("prec", [6, 28, 56])
@pytest.mark.parametrize("mode", [ROUND_HALF_EVEN, ROUND_FLOOR, ROUND_UP])
@pytest.mark.parametrize("ms,hz", [(4., 2000.), (4.000001, 2000.),
    (4.000000000000004, 1999.999999999998), (1000.001, 1e6), (1e-3, 1e6)])
def test_sample_count_has_no_context(prec, mode, ms, hz):
    expected = Fraction(str(ms))*Fraction(str(hz))/1000
    with localcontext() as c:
        c.prec, c.rounding = prec, mode
        if expected.denominator == 1:
            assert acquisition_samples(ms,hz) == expected
        else:
            with pytest.raises(ValueError, match="integer"):
                acquisition_samples(ms,hz)
            with pytest.raises(ValueError, match="integer"):
                conditional.Channel("passive",("input_resistance",),ms,sampling_rate_hz=hz)


@pytest.mark.parametrize("x", [0, -1, True, None, "2", float("inf"), float("nan"), 10**400])
def test_invalid_clock_rejected(x):
    for pair in ((x, 1000.), (1., x)):
        with pytest.raises(ValueError):
            acquisition_samples(*pair)


@pytest.mark.parametrize("start", [1e-15, 1e-40, 1e-300])
def test_elapsed_must_not_round_to_valid_duration(start):
    with pytest.raises(ValueError, match="integer"):
        policy(start_ms=start).validate()


@pytest.mark.parametrize("prec", [6, 28, 56])
def test_exact_lattice_survives_inexact_traps(prec):
    with localcontext() as c:
        c.prec, c.traps[Inexact] = prec, True
        assert acquisition_samples(1000.001,1e6) == 1000001
        with pytest.raises(ValueError):
            acquisition_samples(4.000000000000004,1999.999999999998)
        p = policy(start_ms=.1, stop_ms=1000.1)
        p.validate()
        out = _spike_metrics([.15, .2, 140.05, 1000.1], p)
    assert out["long_pause_fraction"] == 2/3
    assert out["firing_rate_hz"] == 4.


@pytest.mark.parametrize("prec", [6, 28, 56, 64])
def test_spike_slot_and_pause_edges(prec):
    beyond = Decimal("10."+"0"*75+"1")
    after = Decimal("110."+"0"*75+"1")
    with localcontext() as c:
        c.prec = prec
        values = _spike_metrics([10,beyond,110,210],policy())
        assert values["long_pause_fraction"] == 0
        assert _spike_metrics([10,after,210],policy())["long_pause_fraction"] == .5
        with pytest.raises(ValueError, match="sampled interval"):
            _spike_metrics([beyond,10.01],policy())


@pytest.mark.parametrize("sign", [-1,1])
@pytest.mark.parametrize("middle", [[0,0],[0,0,0],[0,11,0],[0,0,11,0],[0,0,0,11,0],[0,0,0,11,0,0,0]])
def test_filtered_runs_still_occupy_original_indices(sign,middle):
    rule=replace(make_rule("EPSC" if sign==-1 else "IPSC"), min_gap_samples=3)
    data=[0]*20+[sign*x for x in [10,10,*middle,10,10,0]]
    if len(middle)<3:
        with pytest.raises(ValueError, match="unresolved"):
            clamp.detect(data,rule,2000)
        return
    report=clamp.detect(data,rule,2000)
    assert [(e["start_index"],e["stop_index"]) for e in report["events"]]==[
        (0,2),(2+len(middle),4+len(middle))]
    assert len(report["discarded_short"]) == middle.count(11)
    assert sum(e["absolute_pC"] for e in report["events"]) == .02


def test_frozen_clock_and_gap_contract():
    r = make_rule("IPSC")
    ch = conditional.Channel("IPSC", ("event_rate",), 4., 0., sampling_rate_hz=2000.)
    registered = json.loads(clamp.preprocessing_bytes((ch,),(r,)))
    assert registered["schema"] == "threshold-run-clamp/4"
    assert registered["gap"] == "original_indices_between_retained_runs_including_discarded_short"
    assert registered["clock"] == "positive_integer_samples_exact_decimal"
    p = policy()
    targets = {t.name:vars(t) for t in p.endpoints()}
    spec = p.payload(targets)
    assert spec["schema"] == "detected-spike-measurement/4"
    assert spec["clock"] == registered["clock"]


@pytest.mark.parametrize("j,field,text", [
    (0,"duration_ms","1000.00000000000000001"),(3,"sampling_rate_hz","20000.0000000000001"),
    (0,"holding_mV","-60.0000000000000001"),(3,"holding_mV","1e-400"),
    (4,"duration_ms","999.999999999999999999"),(4,"temperature_C","35.00000000000000001"),
    (0,"sampling_rate_hz","2_0000"), (4,"sampling_rate_hz","NaN")])
def test_summary_csv_does_not_round_metadata(tmp_path,j,field,text):
    def edit(owner,number,rows):
        if (owner,number)==(0,j):
            for row in rows:
                row[field]=text
    reg, opt, shared, files, *_ = summary_fixture(tmp_path,edit=edit)
    key=conditional.freeze_inputs(reg,**opt,**shared)
    for _ in range(2):
        with pytest.raises(ValueError):
            conditional.issue_inputs(reg,**shared,plan_sha256=key,files=files)
    root=shared["custody"].location
    assert (root/"inputs.failed.json").exists() and not (root/"inputs.issued.json").exists()


def test_sampled_temperature_must_match_summary_exactly(tmp_path):
    def edit(i,j,raw,rows):
        if i==j==0:
            for row in rows:
                row["temperature_C"]="34.00000000000000001"
    reg,opt,shared,*_=sampled_fixture(tmp_path,edit=edit)
    token=conditional.freeze_inputs(reg,**opt,**shared)
    with pytest.raises(ValueError):
        conditional.issue_inputs(reg,**shared,plan_sha256=token,files=opt["feature_files"],
                                 clamp_files=opt["clamp_files"])


def test_same_decimal_with_e_or_trailing_zeros_is_valid(tmp_path):
    def edit(i,j,rows):
        for row in rows:
            row.update(duration_ms="1e3",temperature_C="3.400e1",sampling_rate_hz="20000.00")
            if j < 4:
                row["holding_mV"]="-6e1" if j<3 else "-0.000"
    reg,opt,shared,files,*_=summary_fixture(tmp_path,edit=edit)
    token=conditional.freeze_inputs(reg,**opt,**shared)
    incoming=conditional.issue_inputs(reg,**shared,plan_sha256=token,files=files)
    assert len(incoming["rows"])==4


def test_policy_change_rejected_before_acquisition_access(tmp_path,monkeypatch):
    original=SpikePolicy.payload
    def different_policy(self,endpoints):
        return dict(original(self,endpoints),schema="detected-spike-measurement/3")
    reg,opt,shared,files,*_=summary_fixture(tmp_path)
    with monkeypatch.context() as changes:
        changes.setattr(SpikePolicy,"payload",different_policy)
        token=conditional.freeze_inputs(reg,**opt,**shared)
    with pytest.raises(ValueError):
        conditional.issue_inputs(reg,**shared,plan_sha256=token,files=files)
    assert not (shared["custody"].location/conditional.ACCESS).exists()
