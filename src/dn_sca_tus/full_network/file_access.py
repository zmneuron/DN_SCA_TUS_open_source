"""Custodian-side path, file identity and byte checks in that order.

Only for a locally staged read-only study snapshot. File metadata alone is
not evidence of the stated source. The custodian must independently verify
the crosswalk and prevent edits during this window.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import stat


def _identity(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("stage a separate regular file for each observation")
    return {"device":info.st_dev, "inode":info.st_ino, "size":info.st_size,
            "ctime_ns":info.st_ctime_ns, "mtime_ns":info.st_mtime_ns}


def path_pin(path):
    path = Path(path).absolute()
    try:
        if path != path.resolve(strict=True):
            raise ValueError("do not follow links or relative parent components in staged inputs")
        info = path.lstat()
    except (OSError, RuntimeError) as exc:
        raise ValueError("unavailable staged source") from exc
    return dict(_identity(info), path_sha256=sha256(os.fsencode(path)).hexdigest())


def pin_paths(files, expected):
    if set(files) != set(expected):
        raise ValueError("staged files must cover every declared sample exactly once")
    pins = {key:path_pin(path) for key,path in files.items()}
    if len({(p["device"],p["inode"]) for p in pins.values()}) != len(pins):
        raise ValueError("overlapping input and observation files")
    return pins


def ensure_paths(files, pins, *, location_only=False):
    actual = pin_paths(files, pins)
    if location_only:
        if any(row[k] != pins[sid][k] for sid,row in actual.items()
               for k in ("path_sha256","device","inode")):
            raise ValueError("source path or file identity changed since staging")
    elif actual != pins:
        raise ValueError("source path or file identity changed since staging")


@dataclass(frozen=True)
class SourceHandoff:
    """Metadata supplied separately by the custodian. No data files are read here.

    The expected digest must come from an independently controlled record.
    A caller with access to both inputs can fabricate a new local handoff.
    """
    content: bytes
    expected_sha256: str


def _inventory(registry, outcome_files, feature_files, clamp_files, beam_files):
    from .cohort import _encode, HOLDOUTS
    if beam_files and (outcome_files or feature_files or clamp_files):
        raise ValueError("do not combine behavioral development and protected outcome handoffs")
    if beam_files and registry.cohort.evidence_label not in {"animal", "public-neighbor", "synthetic"}:
        raise ValueError("beam handoff requires a registered source category")
    files = {"observation":dict(outcome_files or {}), "beam":dict(beam_files or {}),
             "feature":dict(feature_files or {}), "clamp":dict(clamp_files or {})}
    staged = {(role,key):value for role,paths in files.items() for key,value in paths.items()}
    pins = pin_paths(staged,staged)
    rows = []
    for role, key in sorted(staged):
        sample = registry.resolve(key)
        owner = registry.cohort.resolve(sample.animal_id)
        if (sample.sample_id!=key
                or role!="beam" and owner.split not in HOLDOUTS
                or role=="beam" and (owner.split in HOLDOUTS or sample.modality!="beam_trial"
                    or owner.condition=="D_TUS" and registry.cohort.evidence_label!="synthetic")
                or role=="observation" and sample.modality!="spontaneous"
                or role=="feature" and sample.modality not in {"synaptic_summary","passive_intrinsic"}
                or role=="clamp" and (sample.modality!="synaptic_summary" or key not in files["feature"])):
            raise ValueError("source handoff role or registered sample mismatch")
        digest = sample.original_sha256 if role=="clamp" else sample.source_sha256
        rows.append(dict(role=role,sample_id=key,animal_id=owner.animal_id,unit_id=sample.unit_id,
                         split=owner.split,modality=sample.modality,component=sample.component,
                         file_sha256=digest,pin=pins[role,key]))
    content = _encode(dict(schema="source-handoff/1",registry_sha256=registry.sha256,files=rows))
    return staged,pins,content


def handoff_bytes(registry, *, outcome_files=None, feature_files=None, clamp_files=None, beam_files=None):
    """Acquisition-side inventory of a staged snapshot, using pre-existing registry digests."""
    return _inventory(registry,outcome_files,feature_files,clamp_files,beam_files)[2]


def stage_sources(registry, handoff, *, outcome_files=None, feature_files=None, clamp_files=None, beam_files=None):
    """Validate the first mapping before issuing a permit or opening any study records."""
    staged,pins,content = _inventory(registry,outcome_files,feature_files,clamp_files,beam_files)
    digest = sha256(content).hexdigest()
    if handoff is not None:
        if (type(handoff) is not SourceHandoff or type(handoff.content) is not bytes
                or handoff.content != content or handoff.expected_sha256 != digest):
            raise ValueError("registered source handoff differs from submitted metadata")
        mode = "external_inventory_matched"
    else:
        if registry.cohort.evidence_label in {"animal","public-neighbor"}:
            raise ValueError("measured files need a separately registered source handoff")
        for (role,key),path in staged.items():
            if Path(path).name != key + (".json" if role in ("clamp","beam") else ".csv"):
                raise ValueError("supply a source handoff for noncanonical simulation file names")
        mode = "engineering_sample_filenames"
    return pins,dict(schema="source-handoff/1",mode=mode,sha256=digest,
                     independent_origin_verified=False,records=len(staged))


def read_pinned(path, pin, digest):
    """Opening another split by accidentally swapping paths must not be possible."""
    if path_pin(path) != pin:
        raise ValueError("unregistered source path")
    try:
        fd = os.open(Path(path).absolute(), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as stream:
            before = os.fstat(stream.fileno())
            if _identity(before) != {k:v for k,v in pin.items() if k!="path_sha256"}:
                raise ValueError("changed source identity at open")
            data = stream.read()
            after = os.fstat(stream.fileno())
            if _identity(before) != _identity(after) or len(data)!=before.st_size:
                raise ValueError("source changed during reading")
    except OSError as exc:
        raise ValueError("unable to open registered sample") from exc
    if sha256(data).hexdigest() != digest:
        raise ValueError("source content digest mismatch")
    return data
