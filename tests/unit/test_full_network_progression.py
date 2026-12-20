"""Only synthetic split rosters. Tests probe access attempts, not scientific success."""
import json

import pytest

from dn_sca_tus.full_network.cohort import (
    Animal, Cohort, Custody, Endpoint, Outcome, Prediction, Sample, freeze_holdout, unblind_holdout,
)

FIRST, FINAL = "held_out", "final_confirmatory"
ENDPOINTS = (Endpoint("rate", "spontaneous", "synthetic", "Hz"),
             Endpoint("isi_cv", "spontaneous", "synthetic", "1"))


def study(tmp_path, *, custody=True, final_only=False, uncertain=False):
    animals = (Animal("last","L2",FINAL,"D_TUS","b"),)
    if not final_only:
        animals += (Animal("first","L1",FIRST,"D_TUS","b"),)
    r = Cohort(animals).register(tuple(Sample(
        a.animal_id, a.animal_id, "spontaneous", "synthetic", str(i+1)*64,
        "uncertain" if uncertain and i else "confirmed", unit_id="one",
    ) for i,a in enumerate(animals)))
    return r,dict(ledger=tmp_path/"ledger", custody=Custody(tmp_path/"private","audit") if custody else None)


def put(reg, opts, split, **extra):
    owner = "first" if split == FIRST else "last"
    return freeze_holdout(reg,**opts,split=split,endpoints=ENDPOINTS,uses=(),
        model_sha256="f"*64,preprocessing_sha256="a"*64,
        predictions=[Prediction(owner, e.name, 0.) for e in ENDPOINTS], **extra)


def read(reg, opts, split, key, observed):
    return unblind_holdout(reg,**opts,split=split,freeze_sha256=key,outcomes=observed)


def no_last(reg, opts, key):
    observed=[]
    def reader():
        observed.append(True)
        yield Outcome("last","rate",1.)
    with pytest.raises(ValueError):
        read(reg,opts,FINAL,key,reader())
    assert not observed
    for root in [opts["ledger"]] + ([opts["custody"].location] if opts["custody"] else []):
        assert not (root/f"{FINAL}.opened.json").exists()


@pytest.mark.parametrize("custody", [False,True])
@pytest.mark.parametrize("partial", [False,True])
def test_empty_or_only_one_estimable_cannot_consume_final(tmp_path,custody,partial):
    reg,opts=study(tmp_path,custody=custody)
    first,final=[put(reg,opts,s) for s in (FIRST,FINAL)]
    outcomes = [Outcome("first","rate",0.), Outcome("first","isi_cv",status="silent")] if partial else []
    report=read(reg,opts,FIRST,first,outcomes)
    no_last(reg,opts,final)
    assert report["endpoints"]["rate"]["n_estimable"]==int(partial)
    assert report["endpoints"]["isi_cv"]["mae"] is None
    assert not report["progression"]["required_estimable"]
    assert report["progression"]["scoring_completed"]
    with pytest.raises(ValueError):
        read(reg,opts,FIRST,first,outcomes)


def test_no_final_only_study(tmp_path):
    reg,opts=study(tmp_path,final_only=True)
    with pytest.raises(ValueError,match="held_out"):
        put(reg,opts,FINAL)


@pytest.mark.parametrize("bad", [(),("rate","rate"),("unregistered",), "rate"])
def test_must_freeze_nonempty_subset(tmp_path,bad):
    reg,opts=study(tmp_path)
    with pytest.raises(ValueError):
        put(reg,opts,FIRST,required_endpoints=bad)


def test_no_switch_of_required_endpoints_between_fragments(tmp_path):
    reg,opts=study(tmp_path)
    put(reg,opts,FIRST,required_endpoints=("rate",))
    with pytest.raises(ValueError):
        put(reg,opts,FINAL,required_endpoints=("isi_cv",))


@pytest.mark.parametrize("error", [0.,1000000.])
def test_estimable_not_accuracy_allows_later_disclosure(tmp_path,error):
    reg,opts=study(tmp_path)
    first,final=[put(reg,opts,s,required_endpoints=("rate",)) for s in (FIRST,FINAL)]
    report=read(reg,opts,FIRST,first,[Outcome("first","rate",error)])
    assert report["progression"]["required_estimable"]
    assert report["endpoints"]["rate"]["mae"]==error
    assert report["endpoints"]["isi_cv"]["n_estimable"]==0
    final_report=read(reg,opts,FINAL,final,[])
    assert not final_report["progression"]["required_estimable"]


@pytest.mark.parametrize("custody", [True,False])
@pytest.mark.parametrize("file", ["opened","scores","completion"])
def test_altered_first_records_block_second_reader(tmp_path,custody,file):
    reg,opts=study(tmp_path,custody=custody)
    first,final=[put(reg,opts,s) for s in (FIRST,FINAL)]
    read(reg,opts,FIRST,first,[Outcome("first",e.name,0.) for e in ENDPOINTS])
    path=opts["ledger"]/f"{FIRST}.{file}.json"
    doc=json.loads(path.read_bytes())
    doc["extraneous"]=True
    path.write_text(json.dumps(doc,sort_keys=True,separators=(",",":")))
    no_last(reg,opts,final)


def test_joint_exclusion_is_one_sample_with_both_reasons(tmp_path):
    reg,opts=study(tmp_path,uncertain=True)
    first,final=[put(reg,opts,s) for s in (FIRST,FINAL)]
    row=read(reg,opts,FIRST,first,[Outcome("first","rate",status="qc_failed")])["endpoints"]["rate"]["animals"][0]
    assert row["n_eligible"]==0 and row["n_registered_samples"]==1
    assert row["unit_status"]==[dict(sample_id="first",unit_id="one",identity_status="uncertain",
                                     outcome_status="qc_failed",eligible=False)]
    assert row["exclusion_combinations"]=={"identity_uncertain+qc_failed":1}
    assert sum(row["missing_reasons"].values())==1
    no_last(reg,opts,final)
