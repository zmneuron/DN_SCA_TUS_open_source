"""Protect the very first association between a blinded sample and a file."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import os

import pytest

from dn_sca_tus.full_network import file_access
from dn_sca_tus.full_network.cohort import Cohort, Prediction, freeze_holdout
from dn_sca_tus.full_network.conditional import freeze_inputs, issue_inputs
from dn_sca_tus.full_network.measurements import SealedSpikeFiles
from scripts.research.audit_network_clamp import fixture
from scripts.research.audit_network_progression import fixture as spikes

ROLES=("outcome_files","feature_files","clamp_files")


def handoff(reg,opts):
    raw=file_access.handoff_bytes(reg,**{key:opts[key] for key in ROLES if key in opts})
    return file_access.SourceHandoff(raw,sha256(raw).hexdigest())


def watch(files,monkeypatch):
    names={Path(p).absolute() for p in files}
    calls=[]
    for source,method in [(os,"open"),(Path,"open")]:
        original=getattr(source,method)
        def spy(path,*args,previous=original,**kw):
            if Path(path).absolute() in names:
                calls.append(path)
            return previous(path,*args,**kw)
        monkeypatch.setattr(source,method,spy)
    return calls


@pytest.mark.parametrize("role",ROLES)
@pytest.mark.parametrize("mode",["registered_name","external"])
def test_swapped_initial_locations_are_not_opened(tmp_path,monkeypatch,role,mode):
    reg,opts,kw,*_=fixture(tmp_path)
    calls=watch([p for r in ROLES for p in opts[r].values()],monkeypatch)
    if mode=="external":
        opts["handoff"]=handoff(reg,opts)
    files=opts[role]
    a,b=list(files)[::len(files)//2]
    files[a],files[b]=files[b],files[a]
    with pytest.raises(ValueError):
        freeze_inputs(reg,**opts,**kw)
    assert not calls and not (kw["custody"].location/"inputs.plan.json").exists()


def test_arbitrary_names_work_with_acquisition_metadata(tmp_path,monkeypatch):
    reg,opts,kw,*_=fixture(tmp_path)
    for role in ROLES:
        for k,path in opts[role].items():
            new=path.with_name(sha256(path.name.encode()).hexdigest()+".dat")
            path.rename(new)
            opts[role][k]=new
    calls=watch([p for r in ROLES for p in opts[r].values()],monkeypatch)
    with pytest.raises(ValueError):
        freeze_inputs(reg,**opts,**kw)
    metadata=handoff(reg,opts)
    code=freeze_inputs(reg,**opts,**kw,handoff=metadata)
    assert not calls
    packet=issue_inputs(reg,**kw,plan_sha256=code,files=opts["feature_files"],clamp_files=opts["clamp_files"])
    assert len(calls)==16 and not set(calls)&set(opts["outcome_files"].values())
    assert metadata.expected_sha256 not in str(packet)


@pytest.mark.parametrize("change",["digest","contents","registry","rename","rewrite","clamp_role","hardlink"])
def test_handoff_changes_before_freeze_never_open_a_data_file(tmp_path,monkeypatch,change):
    reg,opts,kw,*_=fixture(tmp_path)
    original=handoff(reg,opts)
    paths=opts["outcome_files"]
    k=next(iter(paths))
    if change=="digest":
        original=replace(original,expected_sha256="a"*64)
    if change=="contents":
        original=replace(original,content=original.content+b" ")
    if change=="registry":
        reg=reg.cohort.register(tuple(replace(s,source_sha256="f"*64) if s.sample_id==k else s for s in reg.samples))
    if change=="rename":
        paths[k]=paths[k].rename(tmp_path/"new")
    if change=="rewrite":
        p=paths[k]
        old=p.stat()
        p.write_bytes(b"x"*old.st_size)
        os.utime(p,ns=(old.st_atime_ns,old.st_mtime_ns))
    if change=="clamp_role":
        a=next(iter(opts["clamp_files"]))
        opts["feature_files"][a],opts["clamp_files"][a]=opts["clamp_files"][a],opts["feature_files"][a]
    if change=="hardlink":
        os.link(paths[k],tmp_path/"another")
    calls=watch([p for r in ROLES for p in opts[r].values()],monkeypatch)
    with pytest.raises(ValueError):
        freeze_inputs(reg,**opts,**kw,handoff=original)
    assert not calls


@pytest.mark.parametrize("label",["synthetic","animal","public-neighbor"])
def test_observations_only_require_matching_external_record_for_measured(tmp_path,monkeypatch,label):
    reg,policy,paths,kw=spikes(tmp_path,[10,20,30])
    if label!="synthetic":
        policy=replace(policy,preparation="terminal_slice")
        reg=Cohort(reg.cohort.animals,label).register(tuple(
            replace(s,evidence_label=label,preparation="terminal_slice") for s in reg.samples))
    args=dict(**kw,split="held_out",endpoints=policy.endpoints(["firing_rate_hz"]),uses=(),
        predictions=[Prediction(a.animal_id,"firing_rate_hz",0.) for a in reg.cohort.animals if a.split=="held_out"],
        model_sha256="b"*64,preprocessing_sha256="c"*64,measurement_policy=policy,
        sealed_files=SealedSpikeFiles(paths))
    calls=watch(paths.values(),monkeypatch)
    if label!="synthetic":
        with pytest.raises(ValueError,match="handoff"):
            freeze_holdout(reg,**args)
    else:
        swapped=dict(paths)
        swapped["sample-0"],swapped["sample-2"]=swapped["sample-2"],swapped["sample-0"]
        with pytest.raises(ValueError):
            freeze_holdout(reg,**{**args,"sealed_files":SealedSpikeFiles(swapped)})
    assert freeze_holdout(reg,**args,handoff=handoff(reg,dict(outcome_files=paths)))
    assert not calls


@pytest.mark.parametrize("role",["clamp_files","feature_files"])
def test_in_place_update_after_plan_stops_before_first_read(tmp_path,monkeypatch,role):
    reg,opts,kw,*_=fixture(tmp_path)
    key=freeze_inputs(reg,**opts,**kw)
    path=list(opts[role].values())[-1]
    info=path.stat()
    path.write_bytes(b"x"*info.st_size)
    os.utime(path,ns=(info.st_atime_ns,info.st_mtime_ns))
    calls=watch([p for r in ROLES for p in opts[r].values()],monkeypatch)
    with pytest.raises(ValueError):
        issue_inputs(reg,**kw,plan_sha256=key,files=opts["feature_files"],clamp_files=opts["clamp_files"])
    assert not calls
