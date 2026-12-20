"""Anonymity, equal decimal inputs, ambiguous polarity and repeat exports."""
from copy import deepcopy
import json
import pytest

from dn_sca_tus.full_network.clamp import _quality
from dn_sca_tus.full_network.cohort import unblind_holdout
from dn_sca_tus.full_network.conditional import (
    freeze_inputs, issue_inputs, seal_predictions, prediction_response, Channel,
)
from scripts.research.audit_network_clamp import fixture, make_rule
from scripts.research.audit_network_conditional import fixture as summary_fixture


def prepare(bundle, *, required_endpoints=None):
    reg,opts,shared,artifacts,outcomes=bundle
    digest=freeze_inputs(reg,**opts,**shared,required_endpoints=required_endpoints)
    packet=issue_inputs(reg,**shared,plan_sha256=digest,files=opts["feature_files"],
                        clamp_files=opts.get("clamp_files"))
    return digest,packet


def build(tmp_path,raw):
    if raw:
        return fixture(tmp_path)
    reg,opts,shared,_,artifacts,outcomes=summary_fixture(tmp_path)
    return reg,opts,shared,artifacts,outcomes


@pytest.mark.parametrize("raw",[False,True])
def test_artifact_and_custody_bind_verification_through_scoring(tmp_path,raw):
    f=build(tmp_path,raw)
    reg,opts,shared,artifacts,outcomes=f
    key,packet=prepare(f)
    expected={name:"sampled_clamp_recomputed" if raw else "summary_only" for name in ("EPSC","IPSC")}
    if not raw:
        expected["passive"]="summary_only"
    assert packet["schema"]=="anonymous-conditional-inputs/3"
    assert packet["input_verification"]==expected
    assert packet["verified_origin"] is None and not packet["algorithm_execution_verified"]
    response=prediction_response(packet,{t:{"firing_rate_hz":0.} for t in packet["rows"]},artifacts=artifacts)
    assert response["input_verification"]==expected
    keys=seal_predictions(reg,**shared,plan_sha256=key,response=response)
    root=shared["custody"].location
    for name in ("plan","issued","bound"):
        assert json.loads((root/f"inputs.{name}.json").read_bytes())["input_verification"]==expected
    for split in ("held_out","final_confirmatory"):
        report=unblind_holdout(reg,**shared,split=split,freeze_sha256=keys[split],outcomes=outcomes[split])
        assert report["input_verification"]==expected
        assert report["verified_origin"] is None and not report["algorithm_execution_verified"]


def test_raw_preprocessing_cannot_be_downgraded_before_freeze(tmp_path):
    reg,opts,shared,*_=fixture(tmp_path)
    opts.pop("clamp_rules")
    opts.pop("clamp_files")
    with pytest.raises(ValueError):
        freeze_inputs(reg,**opts,**shared)
    assert not shared["custody"].location.exists()


@pytest.mark.parametrize("raw",[True,False])
def test_verification_mode_cannot_change_in_transit(tmp_path,raw):
    f=build(tmp_path,raw)
    reg,opts,shared,artifacts,outcomes=f
    key,packet=prepare(f)
    predictions={t:{"firing_rate_hz":0.} for t in packet["rows"]}
    response=prediction_response(packet,predictions,artifacts=artifacts)
    fake=deepcopy(packet)
    fake["input_verification"]["EPSC"]="summary_only" if raw else "sampled_clamp_recomputed"
    with pytest.raises(ValueError):
        prediction_response(fake,predictions,artifacts=artifacts)
    response["input_verification"]=fake["input_verification"]
    with pytest.raises(ValueError):
        seal_predictions(reg,**shared,plan_sha256=key,response=response)
    assert not (shared["ledger"]/"held_out.freeze.json").exists()


@pytest.mark.parametrize("duplicate",[1,2])
@pytest.mark.parametrize("flat",[False,True])
def test_repeated_signal_with_new_ownership_pauses_entire_batch(tmp_path,duplicate,flat):
    def edit(i,j,raw,rows):
        if j==0 and i in (0,duplicate):
            values=[0 if flat or v==1.5+i else v-1.5-i for v in raw["current_pA"]]
            raw["current_pA"]=[int(v) for v in values] if i==0 else [float(v) if v else -0. for v in values]
    f=fixture(tmp_path,features=("event_rate",),events=not flat,edit=edit)
    with pytest.raises(ValueError,match="waveform"):
        prepare(f)
    root=f[2]["custody"].location
    conflict=json.loads((root/"inputs.signal_conflict.json").read_bytes())
    assert conflict["duplicate_acquisition_proven"] is False
    assert conflict["groups"][0]["samples"]==["fixture-0-0",f"fixture-{duplicate}-0"]
    assert (root/"inputs.failed.json").exists() and not (root/"inputs.issued.json").exists()


@pytest.mark.parametrize("hold,passed",[(-.1,False),(-.2,False),(-.20000000000000004,True)])
def test_declared_force_must_exceed_uncompensated_drop(hold,passed):
    ch=Channel("EPSC",("event_rate",),10.,hold,sampling_rate_hz=1000.)
    raw=dict(command_mV=hold,junction_mV=0.,reversal_mV=0.,compensated=False,series_before_MOhm=10.,
             series_after_MOhm=10.,space_clamp_review="qualified")
    if passed:
        assert _quality(raw,[0.,-20.],ch,make_rule("EPSC"))[-1]==.2
    else:
        with pytest.raises(ValueError):
            _quality(raw,[0.,-20.],ch,make_rule("EPSC"))
