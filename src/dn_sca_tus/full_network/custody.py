"""Joint holdout freeze and one-time disclosure records.

The on-disk facility tests the protocol. For real data its study namespace
must be independently controlled. Local file permissions alone cannot prove
that another ledger, registry or outcome copy does not exist.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path


def _encoded(payload):
    return json.dumps(payload, allow_nan=False, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode()


def _sha(payload):
    return hashlib.sha256(_encoded(payload)).hexdigest()


def _read(path: Path):
    try:
        payload = json.loads(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise ValueError("missing or unreadable custody file") from exc
    if not isinstance(payload, dict):
        raise ValueError("bad custody document")
    return payload


def write_once(path: Path, payload: dict) -> str:
    content = _encoded(payload)
    try:
        with path.open("xb") as stream:
            stream.write(content)
    except FileExistsError as exc:
        raise ValueError(f"ledger entry already exists: {path.name}") from exc
    return hashlib.sha256(content).hexdigest()


def _match(path: Path, record, initialize):
    if initialize and not path.exists():
        write_once(path, record)
    if not path.is_file() or path.read_bytes() != _encoded(record):
        raise ValueError("study ledger or protocol mismatch")


@dataclass(frozen=True)
class Custody:
    """A stable, protected namespace per study, separate from the analyst's ledger."""
    root: Path
    study_id: str

    def __post_init__(self):
        from .cohort import _key
        object.__setattr__(self, "root", Path(self.root).resolve())
        object.__setattr__(self, "study_id", _key(self.study_id))

    @property
    def location(self):
        return self.root / _sha(self.study_id)

    @property
    def identity(self):
        return _sha(str(self.location))


def spent(ledger, split):
    return any((ledger / f"{split}.{kind}.json").exists()
               for kind in ("opened","failed","scores","completion"))


def disclosure_policy(endpoints, required_endpoints=None):
    """Freeze mandatory coverage before access; never threshold prediction accuracy."""
    if isinstance(required_endpoints, (str, bytes)):
        raise ValueError("expected a collection of required endpoint names")
    required = tuple(endpoints if required_endpoints is None else required_endpoints)
    if (not required or any(type(name) is not str or name not in endpoints for name in required)
            or len(required) != len(set(required))):
        raise ValueError("require a nonempty, unique subset of frozen endpoints")
    return {"schema":"estimability-gate/1", "required_endpoints":sorted(required),
            "minimum_estimable_per_required_endpoint":1, "accuracy_gate":False}


def progression(policy, endpoints):
    """Distinguish a completed evaluation from enough observations for the next stage."""
    if disclosure_policy(endpoints,policy["required_endpoints"]) != policy:
        raise ValueError("unknown disclosure rule")
    counts = {}
    for name, score in endpoints.items():
        n = sum(row["observed"] is not None for row in score["animals"])
        if (n != score["n_estimable"] or (score["mae"] is None) != (not n)
                or len(score["animals"]) != score["n_registered"]
                or score["n_missing"] != score["n_registered"]-n):
            raise ValueError("inconsistent scoring denominators")
        counts[name] = n
    missing = [k for k in policy["required_endpoints"] if not counts[k]]
    return {"scoring_completed":True, "required_estimable":not missing,
            "unavailable_required":missing, "n_estimable":counts,
            "policy":policy, "scientific_validation":False}


def _completion(opened, scores):
    return {"schema":"scored-disclosure/1", "opened_sha256":_sha(opened),
            "scores_sha256":_sha(scores), "split":opened["split"],
            "freeze_sha256":opened["freeze_sha256"]}


def finish(ledger, custody, receipt, result):
    """Publish the completion marker last. An interruption still consumes access."""
    split = receipt["split"]
    completion = _completion(receipt, result)
    for root in ([custody.location, ledger] if custody else [ledger]):
        _match(root/f"{split}.opened.json",receipt,False)
        write_once(root/f"{split}.scores.json",result)
        write_once(root/f"{split}.completion.json",completion)


def _earlier_disclosure(ledger, custody, protocol, joint):
    opened = _read(ledger/"held_out.opened.json")
    scores = _read(ledger/"held_out.scores.json")
    if (opened.get("freeze_sha256") != joint["splits"]["held_out"]
            or opened.get("split") != "held_out" or opened.get("joint_sha256") != _sha(joint)
            or opened.get("protocol_sha256") != _sha(protocol)
            or any(scores.get(k) != v for k,v in opened.items())):
        raise ValueError("invalid earlier disclosure")
    documents = {"opened":opened, "scores":scores, "completion":_completion(opened,scores)}
    for root in ([custody.location, ledger] if custody else [ledger]):
        if (root/"held_out.failed.json").exists():
            raise ValueError("earlier disclosure failed")
        for sheet, document in documents.items():
            _match(root/f"held_out.{sheet}.json",document,False)
    if scores.get("endpoints",{}).keys() != protocol["endpoints"].keys():
        raise ValueError("missing earlier endpoint")
    gate = progression(protocol["disclosure_policy"],scores["endpoints"])
    if scores.get("progression") != gate or not gate["required_estimable"]:
        raise ValueError("held_out required endpoints must be estimable before final disclosure")


def _pairing(ledger, custody, protocol_hash, *, initialize):
    if custody is None:
        return
    root = custody.location
    if ledger.resolve() in (root, *root.parents) or root in ledger.resolve().parents:
        raise ValueError("use a custody location separate from the analyst ledger")
    if initialize:
        root.mkdir(parents=True,exist_ok=True)
    _match(root/"protocol.json", {"protocol_sha256":protocol_hash}, initialize)


def _fragment(ledger, split, protocol, custody):
    path = ledger / f"{split}.freeze.json"
    if not path.is_file():
        raise ValueError("all registered holdouts must be frozen before access")
    frozen = _read(path)
    if frozen.get("protocol_sha256") != protocol or frozen.get("split") != split:
        raise ValueError("sibling split protocol mismatch")
    digest = _sha(frozen)
    if path.read_bytes() != _encoded(frozen):
        raise ValueError("noncanonical or altered frozen predictions")
    root = custody.location if custody else ledger
    _match(root / f"{split}.pin.json", {"sha256": digest}, False)
    return digest


def _joint_freeze(ledger, protocol, required, custody):
    entries={}
    for split in required:
        entries[split]=_fragment(ledger,split,protocol,custody)
    return {"schema":"joint-holdout/1","protocol_sha256":protocol,"splits":entries}


def persist(ledger, split, payload, required, custody):
    if any(spent(ledger,s) for s in required):
        raise ValueError("cannot freeze predictions after unblinding")
    if (ledger/f"{split}.freeze.json").exists():
        raise ValueError("ledger entry already exists for this split")
    shared = {k:v for k,v in payload.items() if k not in {"split","predictions"}}
    protocol = dict(shared, ledger_sha256=_sha(str(ledger.resolve())), required_splits=required,
                    custody_sha256=custody.identity if custody else None)
    protocol_hash = _sha(protocol)
    for other in required:
        if (ledger / f"{other}.freeze.json").exists():
            _fragment(ledger, other, protocol_hash, custody)
    _pairing(ledger,custody,protocol_hash,initialize=True)
    _match(ledger/"protocol.json",protocol,True)
    if (ledger/"joint.json").exists():
        raise ValueError("joint freeze already exists")
    record=dict(payload,protocol_sha256=protocol_hash)
    fragment_hash=write_once(ledger/f"{split}.freeze.json",record)
    root = custody.location if custody else ledger
    write_once(root / f"{split}.pin.json", {"sha256":fragment_hash})
    if all((ledger/f"{s}.freeze.json").is_file() for s in required):
        joint=_joint_freeze(ledger,protocol_hash,required,custody)
        write_once(ledger/"joint.json",joint)
        if custody:
            write_once(custody.location/"joint.json",joint)
    return fragment_hash


def reserve(ledger, split, required, custody, digest, receipt):
    """Run under the shared ledger lock. Reserve before opening any outcome."""
    if spent(ledger,split):
        raise ValueError("ledger entry already exists for an attempted disclosure")
    protocol=_read(ledger/"protocol.json")
    if (protocol.get("ledger_sha256")!=_sha(str(ledger.resolve())) or
            protocol.get("required_splits")!=list(required) or
            protocol.get("custody_sha256")!=(custody.identity if custody else None)):
        raise ValueError("unregistered ledger, custodian or split roster")
    protocol_hash=_sha(protocol)
    _pairing(ledger,custody,protocol_hash,initialize=False)
    joint=_joint_freeze(ledger,protocol_hash,required,custody)
    _match(ledger/"joint.json",joint,False)
    if joint["splits"][split]!=digest:
        raise ValueError("freeze digest mismatch inside lock")
    if custody:
        _match(custody.location/"joint.json",joint,False)
        if spent(custody.location,split):
            raise ValueError("disclosure already attempted in protected custody")
    if split=="final_confirmatory":
        if "held_out" not in required:
            raise ValueError("final_confirmatory requires held_out")
        _earlier_disclosure(ledger,custody,protocol,joint)
    receipt.update(protocol_sha256=protocol_hash,joint_sha256=_sha(joint),
                   separate_custody=bool(custody),external_custody_verified=False)
    if custody:
        # Cross-directory token. A crash after its creation consumes access.
        write_once(custody.location/f"{split}.opened.json",receipt)
    write_once(ledger/f"{split}.opened.json",receipt)
