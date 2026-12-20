"""Join independently inventoried masked observations on the custodian side only.

A byte match does not show that a video was acquired or de-identified correctly.
No decoder, network predictor, or permission to open protected outcomes is provided.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from .beam import BeamPolicy, approved_plan
from .beam_trial import (ABSENT, DETAILS, OBSERVED, SPAN_FIELDS, STEP_FIELDS, _identity,
                         _literal, _object, parse_trial)
from .body import FRAME_FIELDS, FRAME_ID, numeric, represent
from .cohort import IDENTITY, Sample, _digest, _encode, _key
from .file_access import SourceHandoff, pin_paths, read_pinned


CLIP = {"clip_code", "clip_sha256", "clip_origin_s", "clock_id", "sync_error_s",
        "intervention_start_s", "intervention_stop_s"}
ASSIGNMENT = CLIP | {"sample_id", "original_sha256", "identity_status", "absent", "status_reason"}
FORM = {"schema", "clip_code", "clip_sha256", "observer_id", "blinded", "release_s", "start_s",
        "end_s", "progress_cm", "terminal", "status_reason", "steps", "intervals", "frames"}
LOCAL_FRAME = FRAME_FIELDS-FRAME_ID


@dataclass(frozen=True)
class Assembly:
    documents: dict[str, bytes]
    samples: tuple[Sample, ...]
    audit: dict


def _json(data):
    return json.loads(data, parse_float=_literal, parse_constant=_literal, object_pairs_hook=_object)


def _verified(handoff):
    if (type(handoff) is not SourceHandoff or type(handoff.content) is not bytes
            or sha256(handoff.content).hexdigest() != _digest(handoff.expected_sha256)):
        raise ValueError("missing or altered observer handoff")
    return _json(handoff.content)


def read_policy(path):
    raw = _json(Path(path).read_bytes())
    try:
        return BeamPolicy(**raw)
    except TypeError as exc:
        raise ValueError("expected a complete beam policy") from exc


def read_plan(path, digest):
    content = Path(path).read_bytes()
    if sha256(content).hexdigest() != _digest(digest):
        raise ValueError("changed plan bytes")
    plan = _json(content)
    if type(plan) is not dict or plan.get("schema") != "beam-plan/2" or _encode(plan) != content:
        raise ValueError("not a canonical beam-plan/2 document")
    return plan


def _code(value):
    if not isinstance(value, str) or re.fullmatch("[0-9a-f]{32}", value) is None:
        raise ValueError("expected an opaque random 128-bit clip code in lowercase hex")
    return value


def _crosswalk(handoff, digest, slots, policy):
    data = _verified(handoff)
    if (type(data) is not dict or data.keys() != {"schema", "plan_sha256", "assignments"}
            or data["schema"] != "beam-crosswalk/1" or data["plan_sha256"] != digest
            or type(data["assignments"]) is not list):
        raise ValueError("invalid private clip crosswalk")
    links, originals, codes, clips = {}, set(), set(), set()
    for row in data["assignments"]:
        if type(row) is not dict or row.keys() != ASSIGNMENT or row["identity_status"] not in IDENTITY:
            raise ValueError("incomplete clip allocation")
        sid = row["sample_id"]
        _key(sid)
        origin = _digest(row["original_sha256"])
        if sid in links or origin in originals:
            raise ValueError("duplicate assignment or original")
        links[sid] = row
        originals.add(origin)
        if row["absent"] is not None:
            if row["absent"] not in ABSENT or any(row[k] is not None for k in CLIP):
                raise ValueError("missing slot cannot carry a clip")
            _key(row["status_reason"])
            continue
        code, clip = _code(row["clip_code"]), _digest(row["clip_sha256"])
        if code in codes or clip in clips:
            raise ValueError("repeated clip identifier or content")
        codes.add(code)
        clips.add(clip)
        _key(row["clock_id"])
        if (row["identity_status"] != "confirmed" or row["status_reason"] is not None
                or numeric(row["clip_origin_s"]) < 0
                or not 0 <= numeric(row["sync_error_s"]) <= numeric(policy.max_sync_error_s)
                or not 0 <= numeric(row["intervention_start_s"]) < numeric(row["intervention_stop_s"])):
            raise ValueError("unconfirmed identity, clock or invalid assignment")
    if set(links) != {slot.sample_id for slot in slots} or originals & clips:
        raise ValueError("incomplete roster or original supplied as masked clip")
    return links, codes


def return_inventory(files, form_digests):
    """Build a return manifest at acquisition with separately retained form digests."""
    if set(files) != set(form_digests):
        raise ValueError("observer roster and form digest keys differ")
    for code, path in files.items():
        if Path(path).name != _code(code)+".json":
            raise ValueError("use a clip code only for the masked form filename")
    pins = pin_paths(files, files)
    records = {code: dict(pin=pins[code], sha256=_digest(form_digests[code])) for code in files}
    return _encode(dict(schema="beam-returns/1", forms=records))


def _permits(files, codes, handoff):
    if set(files) != codes:
        raise ValueError("observer forms do not match the registered clips")
    manifest = _verified(handoff)
    try:
        rows = manifest["forms"]
        digests = {k:v["sha256"] for k,v in rows.items()}
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("invalid masked form inventory") from exc
    if return_inventory(files, digests) != handoff.content or len(set(digests.values())) != len(digests):
        raise ValueError("observer files differ from independent inventory or are duplicated")
    return rows


def _local_time(origin, value):
    if value is None:
        return None
    local = numeric(value)
    exact = local + origin
    translated = represent(exact)
    if local < 0 or numeric(translated) != exact:
        raise ValueError("clip timestamp cannot be translated exactly")
    return translated


def _form(payload, link, slot):
    raw = _json(payload)
    if (type(raw) is not dict or raw.keys() != FORM or raw["schema"] != "beam-observer/1"
            or raw["clip_code"] != link["clip_code"] or raw["clip_sha256"] != link["clip_sha256"]
            or raw["terminal"] not in OBSERVED or raw["blinded"] is not True):
        raise ValueError("invalid or mismatched observer form")
    for name, fields in (("steps", STEP_FIELDS), ("intervals", SPAN_FIELDS), ("frames", LOCAL_FRAME)):
        if type(raw[name]) is not list or any(type(row) is not dict or row.keys() != fields for row in raw[name]):
            raise ValueError("malformed or identifying nested annotation")
    origin = numeric(link["clip_origin_s"])
    def translate(row, keys):
        for field in keys:
            row[field] = _local_time(origin, row[field])
    translate(raw, ("release_s", "start_s", "end_s"))
    for step in raw["steps"]:
        translate(step, ("attempt_s", "contact_s", "off_s"))
        if type(step["slip_times_s"]) is not list:
            raise ValueError("invalid slip times")
        step["slip_times_s"] = [_local_time(origin, t) for t in step["slip_times_s"]]
    for span in raw["intervals"]:
        translate(span, ("start_s", "stop_s"))
    for frame in raw["frames"]:
        translate(frame, ("time_s",))
        frame.update({k: getattr(slot, k) for k in FRAME_ID})
    observed = {k:v for k,v in raw.items() if k not in ("schema","clip_code","clip_sha256")}
    observed.update({k: link[k] for k in ("clock_id","sync_error_s","intervention_start_s","intervention_stop_s")})
    return observed


def assemble_forms(cohort, *, plan, plan_sha256, crosswalk, form_files, returns):
    """Return candidate documents for new registration, never scores or a reusable permit."""
    from types import SimpleNamespace
    policy, slots, current = approved_plan(cohort, plan, plan_sha256)
    links, codes = _crosswalk(crosswalk, plan_sha256, slots, policy)
    paths = {key:Path(p) for key,p in form_files.items()}
    permits = _permits(paths, codes, returns)
    documents, samples = {}, []
    for slot in slots:
        owner = cohort.resolve(slot.animal_id)
        link = links[slot.sample_id]
        fields = dict(sample_id=slot.sample_id, unit_id=slot.unit_id, animal_id=owner.animal_id,
                      original_sha256=_digest(link["original_sha256"]), modality="beam_trial",
                      preparation="synthetic" if current["origin"] == "synthetic" else "behavior",
                      identity_status=link["identity_status"], evidence_label=current["origin"])
        row = _identity(slot, SimpleNamespace(**fields), owner, policy, plan_sha256)
        if link["absent"] is None:
            code = link["clip_code"]
            permit = permits[code]
            payload = read_pinned(paths[code], permit["pin"], permit["sha256"])
            row.update(_form(payload, link, slot))
        else:
            row.update(dict.fromkeys(DETAILS))
            row.update(terminal=link["absent"], status_reason=link["status_reason"],
                       steps=[], intervals=[], frames=[])
        document = _encode(row)
        sample = Sample(**fields, source_sha256=sha256(document).hexdigest())
        parse_trial(document, slot, sample, owner, policy, plan_sha256)
        documents[slot.sample_id] = document
        samples.append(sample)
    cohort.register(samples)
    audit = dict(schema="beam-assembly/1", plan_sha256=plan_sha256, crosswalk_sha256=crosswalk.expected_sha256,
                 returns_sha256=returns.expected_sha256, assigned=len(slots), n_forms=len(codes),
                 derived={s.sample_id:s.source_sha256 for s in samples}, blinding_verified=False,
                 verified_origin=None, biological_validation=False, scored=False)
    return Assembly(documents, tuple(samples), audit)
