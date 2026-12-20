"""Synthetic disclosure attempts. No animal values or model priors."""
from dataclasses import replace
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import shutil

import pytest

from dn_sca_tus.full_network.cohort import (
    Animal, Cohort, Sample, Endpoint, Outcome, DevelopmentUse, Prediction,
    freeze_holdout, unblind_holdout,
)


def h(s):
    return sha256(s.encode()).hexdigest()


def study(both=True):
    animals=[Animal("train","L1","train","H_sham","b"),
             Animal("held","L2","held_out","D_TUS","b")]
    if both:
        animals.append(Animal("final","L3","final_confirmatory","D_TUS","b"))
    cohort=Cohort(tuple(animals))
    return cohort.register(tuple(Sample(a.animal_id,a.animal_id,"spontaneous","terminal_slice",
                    h(a.animal_id),"confirmed",unit_id="c1") for a in animals))


def put(d,r,split="held_out",**extra):
    owner="held" if split=="held_out" else "final"
    opts=dict(endpoints=(Endpoint("rate","spontaneous","terminal_slice","Hz"),),
         predictions=(Prediction(owner,"rate",10.),),uses=(DevelopmentUse("fit",("train",)),),
         model_sha256=h("model"),preprocessing_sha256=h("preprocess"))
    return freeze_holdout(r,ledger=d,split=split,**{**opts,**extra})


def open_one(d,r,key,seen,split="held_out",value=2.,**extra):
    def lazy():
        seen.append(split)
        yield Outcome("held" if split=="held_out" else "final","rate",value)
    return unblind_holdout(r,ledger=d,split=split,freeze_sha256=key,outcomes=lazy(),**extra)


@pytest.mark.parametrize("change",[
    {"model_sha256":h("other")},{"preprocessing_sha256":h("other")},{"uses":()},
    {"endpoints":(Endpoint("rate","spontaneous","in_vivo","Hz"),)}])
def test_versions_pinned_across_splits(tmp_path,change):
    r=study()
    put(tmp_path,r)
    with pytest.raises(ValueError):
        put(tmp_path,r,"final_confirmatory",**change)
    assert not (tmp_path/"final_confirmatory.freeze.json").exists()


def test_no_early_open_or_inverted_order(tmp_path):
    r=study()
    seen=[]
    first=put(tmp_path,r)
    with pytest.raises(ValueError):
        open_one(tmp_path,r,first,seen)
    assert not seen
    second=put(tmp_path,r,"final_confirmatory")
    with pytest.raises(ValueError):
        open_one(tmp_path,r,second,seen,"final_confirmatory")
    assert not seen
    open_one(tmp_path,r,first,seen)
    open_one(tmp_path,r,second,seen,"final_confirmatory")
    assert seen==["held_out","final_confirmatory"]


@pytest.mark.parametrize("error",[False,True])
def test_removing_opened_does_not_enable_second_reader(tmp_path,error):
    r=study(False)
    key=put(tmp_path,r)
    seen=[]
    if error:
        with pytest.raises(ValueError):
            open_one(tmp_path,r,key,seen,value=float("nan"))
    else:
        open_one(tmp_path,r,key,seen)
    (tmp_path/"held_out.opened.json").rename(tmp_path/"archived.opened.json")
    with pytest.raises(ValueError):
        open_one(tmp_path,r,key,seen)
    assert seen==["held_out"]


def test_copy_to_another_directory_does_not_authorize_release(tmp_path):
    first=tmp_path/"first"
    other=tmp_path/"copy"
    seen=[]
    r=study(False)
    frozen=put(first,r)
    shutil.copytree(first,other)
    with pytest.raises(ValueError):
        open_one(other,r,frozen,seen)
    assert not seen


def test_incomplete_sibling_pin_blocks_read(tmp_path):
    r=study()
    held=put(tmp_path,r)
    put(tmp_path,r,"final_confirmatory")
    later=tmp_path/"final_confirmatory.freeze.json"
    later.write_bytes(later.read_bytes().replace(b'10.0',b'11.0'))
    seen=[]
    with pytest.raises(ValueError):
        open_one(tmp_path,r,held,seen)
    assert not seen


def test_firing_rate_negative_forbidden(tmp_path):
    r=study(False)
    with pytest.raises(ValueError):
        put(tmp_path,r,predictions=(Prediction("held","rate",-1.),))
    key=put(tmp_path,r)
    with pytest.raises(ValueError):
        open_one(tmp_path,r,key,[],value=-50.)


def test_preparation_mixing_across_distinct_uses(tmp_path):
    r=study(False)
    r=r.cohort.register((*r.samples, Sample("new","train","spontaneous","in_vivo",h("new"),
                                         "confirmed",unit_id="c2")))
    with pytest.raises(ValueError):
        put(tmp_path,r,uses=(DevelopmentUse("fit",("train",)),DevelopmentUse("fit",("new",))))


def test_racing_releases_consume_only_one_reader(tmp_path):
    r=study(False)
    key=put(tmp_path,r)
    seen=[]
    barrier=Barrier(4)
    def run(k):
        barrier.wait(timeout=10)
        try:
            open_one(tmp_path,r,key,seen)
            return 1
        except ValueError:
            return 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(run,range(4)))==1
    assert seen==["held_out"]


def test_canonical_units_cannot_be_duplicated():
    r=study()
    with pytest.raises(ValueError,match="duplicate independent unit"):
        r.cohort.register((*r.samples,replace(r.samples[-1],unit_id=" Ｃ１ ",sample_id="other",
                                              source_sha256=h("other"))))


def test_separate_custodian_pins_directory_and_spends_across_recreation(tmp_path):
    from dn_sca_tus.full_network.cohort import Custody
    study_key=Custody(tmp_path/"protected","Demo")
    first,other=tmp_path/"first",tmp_path/"other"
    r=study(False)
    digest=put(first,r,custody=study_key)
    seen=[]
    with pytest.raises(ValueError):
        put(other,r,custody=study_key)
    with pytest.raises(ValueError):
        open_one(first,r,digest,seen)
    assert not seen
    replica=tmp_path/"backup"
    shutil.copytree(first,replica)
    open_one(first,r,digest,seen,custody=study_key)
    first.rename(tmp_path/"original")
    replica.rename(first)
    with pytest.raises(ValueError):
        open_one(first,r,digest,seen,custody=study_key)
    assert seen==["held_out"]


def test_custodian_also_pins_earlier_score_before_final(tmp_path):
    from dn_sca_tus.full_network.cohort import Custody
    custody=Custody(tmp_path/"external","Demo")
    ledger=tmp_path/"analyst"
    r=study()
    held=put(ledger,r,custody=custody)
    final=put(ledger,r,"final_confirmatory",custody=custody)
    seen=[]
    open_one(ledger,r,held,seen,custody=custody)
    path=ledger/"held_out.scores.json"
    path.write_bytes(path.read_bytes().replace(b'"observed":2.0',b'"observed":1.0'))
    with pytest.raises(ValueError):
        open_one(ledger,r,final,seen,"final_confirmatory",custody=custody)
    assert seen==["held_out"]


def test_measured_cohort_without_protected_root_cannot_reveal(tmp_path):
    r=study()
    measured=Cohort(r.cohort.animals,"animal").register(tuple(
                    replace(s,evidence_label="animal") for s in r.samples))
    with pytest.raises(ValueError,match="custodian"):
        put(tmp_path,measured)
    assert not list(tmp_path.iterdir())


def test_unbound_input_receipt_cannot_label_a_prediction(tmp_path):
    with pytest.raises(ValueError):
        put(tmp_path,study(),input_receipt_sha256=h("arbitrary"))
    assert not (tmp_path/"held_out.freeze.json").exists()


def test_first_fragment_replacement_caught_before_joint_commit(tmp_path):
    from dn_sca_tus.full_network.cohort import Custody
    ledger=tmp_path/"ledger"
    custody=Custody(tmp_path/"protected","test")
    r=study()
    put(ledger,r,custody=custody)
    path=ledger/"held_out.freeze.json"
    path.write_bytes(path.read_bytes().replace(b'10.0',b'11.0'))
    with pytest.raises(ValueError):
        put(ledger,r,"final_confirmatory",custody=custody)
    assert not (ledger/"joint.json").exists()
    assert not (ledger/"final_confirmatory.freeze.json").exists()
