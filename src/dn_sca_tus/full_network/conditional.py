"""Custodian-side conditional prediction. This module never reads spontaneous recordings.

Stage 1 pins sources and algorithms before measurement access. Stage 2 sends
only anonymous input medians. Stage 3 commits both splits before disclosure.
Keep the ledger, custody files and originals outside the predictor's access.
File checks cannot attest physical separation or actual model execution.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
import math
from pathlib import Path
from secrets import token_hex
from statistics import median
from types import MappingProxyType
from typing import Mapping

from .cohort import (
    DevelopmentUse, Endpoint, HOLDOUTS, Prediction, Registry, _development_lineage,
    _digest, _key, _ledger_guard, _number, _required, _sha, _value, freeze_holdout,
)
from .custody import Custody, _match, _read, disclosure_policy, write_once
from . import clamp, scalar_control
from .file_access import ensure_paths, stage_sources, read_pinned
from .measurements import (PASSIVE_MODALITY, PASSIVE_UNITS, SpikePolicy, _check_row, _declared,
                           acquisition_samples, exact_rows, observation_ids)

FEATURE_HEADER = (
    "sample_id", "animal_id", "unit_id", "split", "condition", "evidence_label",
    "preparation", "identity_status", "nucleus", "laterality", "cell_class",
    "temperature_C", "recording_mode", "component", "holding_mV", "duration_ms",
    "sampling_rate_hz", "event_count", "iei_sd", "original_sha256", "preprocessing_sha256", "feature", "unit", "value",
)
_NUMERIC_METADATA = frozenset(("duration_ms","sampling_rate_hz","temperature_C","holding_mV"))
PASSIVE = PASSIVE_UNITS
SYNAPTIC = MappingProxyType({"event_rate": "Hz", "mean_abs_peak": "pA", "mean_abs_charge": "pC",
                              "rise": "ms", "decay": "ms", "iei_cv": "1"})
ALGORITHMS = ("code_sha256", "model_sha256", "parameters_sha256", "preprocessing_sha256")
PLAN = "inputs.plan.json"
ACCESS = "inputs.opened.json"
ISSUED = "inputs.issued.json"
BOUND = "inputs.bound.json"


def _levels(names, originals):
    return {name:("sampled_clamp_recomputed" if originals and name!="passive" else "summary_only")
            for name in names}


def _check_preprocessing(channels, rules, digest):
    expected = (clamp.preprocessing_bytes(channels,rules) if rules
                else clamp.summary_preprocessing_bytes())
    if sha256(expected).hexdigest() != _digest(digest):
        raise ValueError("preprocessing artifact differs from declared input verification")


def _check_repeated_signals(audits, root, digest):
    groups = {}
    for key,audit in audits.items():
        groups.setdefault(audit["signal_sha256"],[]).append(key)
    collisions = [dict(signal_sha256=k,samples=sorted(ids))
                  for k,ids in sorted(groups.items()) if len(ids)>1]
    if collisions:
        write_once(root/"inputs.signal_conflict.json",dict(
            schema="signal-collision/1",plan_sha256=digest,groups=collisions,
            duplicate_acquisition_proven=False,automatic_exclusion=False,
            status="requires_independent_acquisition_review"))
        raise ValueError("identical sampled waveform and clock require independent source review")


@dataclass(frozen=True)
class Channel:
    """One acquisition protocol. EPSC and IPSC summaries retain separate clocks."""
    name: str
    features: tuple[str, ...]
    duration_ms: float
    holding_mV: float | None = None
    sampling_rate_hz: float = field(kw_only=True)

    def __post_init__(self):
        if self.name not in {"passive", "EPSC", "IPSC"}:
            raise ValueError("only independent passive membrane and synaptic measurements are allowed")
        object.__setattr__(self, "features", tuple(self.features))
        if (not self.features or len(set(self.features)) != len(self.features)
                or set(self.features) - self.units.keys() or _number(self.duration_ms) <= 0):
            raise ValueError("invalid input feature list or acquisition duration")
        acquisition_samples(self.duration_ms, self.sampling_rate_hz)
        if self.name == "passive":
            if self.holding_mV is not None:
                raise ValueError("no voltage clamp holding value for passive current clamp")
        else:
            _number(self.holding_mV)

    @property
    def units(self):
        return PASSIVE if self.name == "passive" else SYNAPTIC

    @property
    def pair(self):
        if self.name == "passive":
            return PASSIVE_MODALITY, None
        return "synaptic_summary", self.name


def _layout(ledger, custody):
    if type(custody) is not Custody:
        raise ValueError("a separate custodian is required for conditional predictions")
    ledger = Path(ledger).resolve()
    root = custody.location
    if ledger == root or ledger in root.parents or root in ledger.parents:
        raise ValueError("keep study files separate from protected custody")
    return ledger, root


def _roster(registry, policy, channels):
    pairs = {ch.pair:ch.name for ch in channels}
    if not pairs or len(pairs) != len(channels):
        raise ValueError("require unique declared channels")
    owners = {a.animal_id for a in registry.cohort.animals if a.split in HOLDOUTS}
    if not owners or registry.cohort.evidence_label not in {"animal", "synthetic", "public-neighbor"}:
        raise ValueError("no eligible registered holdout")
    rows = {owner:{ch.name:[] for ch in channels} for owner in sorted(owners)}
    targets = {(s.animal_id,_key(s.unit_id)) for s in registry.samples if s.modality == "spontaneous"}
    for sample in registry.samples:
        if sample.animal_id not in rows:
            continue
        key = (_key(sample.modality), sample.component)
        if key not in pairs:
            continue
        if (sample.modality != key[0] or sample.identity_status != "confirmed"
                or sample.preparation != policy.preparation):
            raise ValueError("ambiguous feature identity or preparation")
        if (sample.animal_id, _key(sample.unit_id)) in targets:
            raise ValueError("prediction inputs and outcomes require independent cells in this design")
        rows[sample.animal_id][pairs[key]].append(sample.sample_id)
    if any(not ids for entry in rows.values() for ids in entry.values()):
        raise ValueError("incomplete conditional inputs for the registered roster")
    return rows


def freeze_inputs(registry: Registry, *, ledger: Path, custody: Custody,
                  measurement_policy: SpikePolicy, channels, endpoint_names, uses, feature_files, outcome_files,
                  code_sha256, model_sha256, parameters_sha256, preprocessing_sha256, seed: int,
                  clamp_files: Mapping[str, Path] | None = None, clamp_rules=(),
                  required_endpoints=None, handoff=None, execution=None) -> str:
    """Custodian freezes one protocol for all splits, without opening recordings."""
    ledger, root = _layout(ledger, custody)
    required = _required(registry, custody)
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError("invalid prediction seed")
    if type(measurement_policy) is not SpikePolicy:
        raise ValueError("spike measurement contract required")
    registry.check_development_sources(code_sha256, model_sha256, parameters_sha256, preprocessing_sha256)
    measurement_policy.validate_roster(registry)
    endpoints = {e.name:asdict(e) for e in measurement_policy.endpoints(endpoint_names)}
    channels = tuple(channels)
    if any(type(c) is not Channel for c in channels):
        raise ValueError("unrecognized input channel")
    records = _roster(registry, measurement_policy, channels)
    inputs = {s for rows in records.values() for ids in rows.values() for s in ids}
    targets = observation_ids(registry, measurement_policy)
    if set(feature_files) != inputs or set(outcome_files) != targets or inputs & targets:
        raise ValueError("staged inputs and outcomes must be complete and disjoint")
    rules = tuple(clamp_rules)
    if (clamp_files is None) != (not rules):
        raise ValueError("stage all voltage-clamp originals together with their rules")
    raw = {} if clamp_files is None else dict(clamp_files)
    if rules:
        required_raw = {s for s in inputs if registry.resolve(s).modality == "synaptic_summary"}
        if (set(raw) != required_raw or not required_raw or any(
                registry.resolve(s).original_sha256 == registry.resolve(s).source_sha256 for s in raw)):
            raise ValueError("need one distinct original per synaptic summary")
    _check_preprocessing(channels,rules,preprocessing_sha256)
    registry.check_development_sources(*(rule.acquisition_filter_sha256 for rule in rules))
    lineage = _development_lineage(registry, uses)
    measurement_policy.validate_development(registry, lineage)
    measurement_policy.development_algorithm_matches(
        registry, lineage, code_sha256, model_sha256, parameters_sha256, preprocessing_sha256,
        *(rule.acquisition_filter_sha256 for rule in rules))
    pins, origin = stage_sources(registry,handoff,outcome_files=outcome_files,
                                 feature_files=feature_files,clamp_files=raw)
    plan = {
        "feature_pins":{k:pins["feature",k] for k in inputs},
        "outcome_pins":{k:pins["observation",k] for k in targets}, "source_handoff":origin,
        "schema":"conditional-plan/4", "ledger_sha256":_sha(str(ledger)),
        "input_verification":_levels((ch.name for ch in channels),bool(rules)),
        "custody_sha256":custody.identity, "registry_sha256":registry.sha256,
        "splits":required, "uses":lineage,
        "code_sha256":_digest(code_sha256), "model_sha256":_digest(model_sha256),
        "parameters_sha256":_digest(parameters_sha256), "preprocessing_sha256":_digest(preprocessing_sha256),
        "seed":seed, "channels":[asdict(c) for c in channels],
        "endpoints":endpoints, "measurement":measurement_policy.payload(endpoints),
        "disclosure_policy":disclosure_policy(endpoints,required_endpoints),
        "records":records, "aggregator":"median_of_independent_cells_for_each_channel",
        "score":"equal_mouse_mae", "evidence_label":registry.cohort.evidence_label,
    }
    if rules:
        plan.update(clamp_rules=[asdict(r) for r in rules],
                    clamp_pins={s:pins[("clamp",s)] for s in raw})
    if execution is not None:
        if type(execution) is not str or execution != scalar_control.NAME:
            raise ValueError("unknown conditional execution mode")
        plan["execution"] = execution
        scalar_control.validate_plan(plan)
    ledger.mkdir(parents=True, exist_ok=True)
    with _ledger_guard(ledger, registry.sha256, initialize=True):
        if any((d/name).exists() for d in (ledger,root)
               for name in (PLAN, ACCESS, ISSUED, BOUND, "protocol.json", "joint.json")):
            raise ValueError("plan or predictions already frozen")
        root.mkdir(parents=True,exist_ok=True)
        digest = write_once(root/PLAN,plan)
        write_once(ledger/PLAN,{"sha256":digest})
        return digest


def freeze_scalar_control(registry: Registry, *, ledger: Path, custody: Custody,
                          measurement_policy: SpikePolicy, channel: Channel, feature_files,
                          outcome_files, seed: int, handoff=None) -> str:
    """Bind an in-custody arithmetic control to a single synthetic passive feature."""
    if (registry.cohort.evidence_label != "synthetic" or type(measurement_policy) is not SpikePolicy
            or measurement_policy.preparation != "synthetic" or type(channel) is not Channel
            or channel.name != "passive" or channel.features != ("input_resistance",)):
        raise ValueError("synthetic passive control only")
    return freeze_inputs(registry, ledger=ledger, custody=custody, measurement_policy=measurement_policy,
                         channels=(channel,), endpoint_names=(scalar_control.TARGET,), uses=(),
                         feature_files=feature_files, outcome_files=outcome_files, seed=seed,
                         handoff=handoff, execution=scalar_control.NAME, **scalar_control.pins())


def _plan(ledger, custody, registry, digest):
    ledger, root = _layout(ledger, custody)
    plan = _read(root/PLAN)
    if (_digest(digest) != _sha(plan) or plan["ledger_sha256"] != _sha(str(ledger))
            or plan["registry_sha256"] != registry.sha256 or plan["custody_sha256"] != custody.identity):
        raise ValueError("conditional plan, registry, custody or ledger changed")
    _match(ledger/PLAN, {"sha256":digest}, False)
    if "execution" in plan:
        scalar_control.validate_plan(plan)
    # Old, not-yet-opened plans must meet the same separation rule as newly created ones.
    registry.check_development_sources(
        plan["measurement"]["settings"]["detector_sha256"], *(plan[k] for k in ALGORITHMS),
        *(rule["acquisition_filter_sha256"] for rule in plan.get("clamp_rules", ())))
    policy = SpikePolicy(**plan["measurement"]["settings"])
    if policy.payload(plan["endpoints"]) != plan["measurement"]:
        raise ValueError("spike measurement rules differ from the frozen conditional plan")
    policy.validate_roster(registry)
    policy.validate_development(registry, plan["uses"])
    matches = policy.development_algorithm_matches(
        registry, plan["uses"], *(plan[k] for k in ALGORITHMS),
        *(rule["acquisition_filter_sha256"] for rule in plan.get("clamp_rules", ())))
    return plan, matches


def _features(path, registry, sample, channel, policy, preprocessing, pin):
    data = read_pinned(path, pin, sample.source_sha256)
    result = {}
    identity = None
    for row in exact_rows(data, FEATURE_HEADER):
        _check_row(registry,sample,row)
        fixed = tuple(_declared(row[k]) if k in _NUMERIC_METADATA and row[k] else row[k]
                      for k in FEATURE_HEADER[:-3])
        if identity is None:
            identity = fixed
        if identity != fixed:
            raise ValueError("one feature file cannot mix acquisition conditions")
        passive = channel.name == "passive"
        mode = "current_clamp" if passive else "voltage_clamp"
        if (row["recording_mode"] != mode or row["component"] != (sample.component or "")
                or _digest(row["preprocessing_sha256"]) != preprocessing
                or _digest(row["original_sha256"]) != sample.original_sha256
                or any(row[k] != getattr(policy,k) for k in ("nucleus","laterality","cell_class"))
                or not _declared(policy.min_temperature_C) <= _declared(row["temperature_C"]) <= _declared(policy.max_temperature_C)
                or _declared(row["duration_ms"]) != _declared(channel.duration_ms)
                or _declared(row["sampling_rate_hz"]) != _declared(channel.sampling_rate_hz)
                or (passive and row["holding_mV"])
                or (not passive and _declared(row["holding_mV"]) != _declared(channel.holding_mV))):
            raise ValueError("independent input conflicts with frozen protocol")
        if passive:
            if row["event_count"] or row["iei_sd"]:
                raise ValueError("event metadata on a passive recording")
        else:
            n = int(row["event_count"])
            if (str(n)!=row["event_count"] or row["iei_sd"]!="sample"
                    or not 0 <= n <= acquisition_samples(channel.duration_ms,channel.sampling_rate_hz)):
                raise ValueError("invalid event count, sampling clock or standard deviation rule")
        key = row["feature"]
        if key not in channel.features or row["unit"] != channel.units[key] or key in result:
            raise ValueError("unexpected, duplicated or incorrectly scaled input")
        x = _number(float(row["value"]))
        if x < 0 or (x == 0 and key not in {"event_rate","iei_cv"}):
            raise ValueError("measurement outside its domain")
        if key == "event_rate":
            count = x * channel.duration_ms / 1000.
            if not math.isfinite(count) or abs(count-n) > 1e-8:
                raise ValueError("event rate conflicts with integer count and frozen duration")
            # A formatting tolerance must never become a predictor-side group code.
            x = _number(n * 1000. / channel.duration_ms)
        if not passive and key != "event_rate" and not n:
            raise ValueError("no peak or interval statistics at zero events")
        if key == "iei_cv" and (n<3 or x>=math.sqrt(n-1)):
            raise ValueError("IEI CV incompatible with positive intervals and sample count")
        result[key] = x if x else 0.
    if set(result) != set(channel.features):
        raise ValueError("incomplete recording features")
    return result, row


def issue_inputs(registry: Registry, *, ledger: Path, custody: Custody, plan_sha256: str,
                 files: Mapping[str, Path], clamp_files: Mapping[str, Path] | None = None) -> dict:
    """Reserve once, then export de-identified medians. Never export the crosswalk."""
    return _issue(registry, ledger, custody, plan_sha256, files, clamp_files, scalar=False)


def _issue(registry, ledger, custody, plan_sha256, files, clamp_files, *, scalar):
    ledger, root = _layout(ledger,custody)
    with _ledger_guard(ledger,registry.sha256,initialize=False):
        plan, _ = _plan(ledger,custody,registry,plan_sha256)
        if scalar != (plan.get("execution") == scalar_control.NAME):
            raise ValueError("incompatible conditional execution mode")
        expected = {s for rows in plan["records"].values() for ids in rows.values() for s in ids}
        files = dict(files)
        if set(files) != expected:
            raise ValueError("unexpected feature roster")
        ensure_paths(files, plan["feature_pins"],location_only=True)
        if ("clamp_pins" in plan) != (clamp_files is not None):
            raise ValueError("clamp originals differ from the frozen release mode")
        originals = {} if clamp_files is None else dict(clamp_files)
        ensure_paths(originals,plan.get("clamp_pins",{}),location_only=True)
        if any((root/name).exists() for name in (ACCESS, ISSUED, BOUND, "inputs.failed.json","protocol.json",
                                                  scalar_control.AUDIT)):
            raise ValueError("conditional inputs already attempted or locked")
        # Resolve pure version/contract conflicts first. Reading a staged sample
        # still requires the single-use marker, including failed data attempts.
        policy = SpikePolicy(**plan["measurement"]["settings"])
        channels = [Channel(**c) for c in plan["channels"]]
        rules = {r["component"]:clamp.ClampRule(**r) for r in plan.get("clamp_rules",())}
        _check_preprocessing(channels,tuple(rules.values()),plan["preprocessing_sha256"])
        if plan["input_verification"] != _levels((c.name for c in channels),bool(rules)):
            raise ValueError("inconsistent input verification")
        write_once(root/ACCESS,{"plan_sha256":plan_sha256})
    try:
        ensure_paths(files,plan["feature_pins"])
        ensure_paths(originals,plan.get("clamp_pins",{}))
        audits = {}
        tokens, values, scalar_inputs = {}, {}, {}
        for owner, recordings in plan["records"].items():
            token = token_hex(16)
            if token in tokens:
                raise ValueError("duplicate blind code")
            tokens[token] = owner
            row = {}
            for ch in channels:
                summaries = []
                for s in recordings[ch.name]:
                    sample = registry.resolve(s)
                    obs, metadata = _features(files[s],registry,sample,ch,policy,
                                              plan["preprocessing_sha256"],plan["feature_pins"][s])
                    if ch.name in rules:
                        obs, audits[s] = clamp.recompute(originals[s],plan["clamp_pins"][s],registry,
                                                        sample,ch,rules[ch.name],metadata,obs)
                    summaries.append(obs)
                for key in ch.features:
                    row[f"{ch.name}.{key}"] = _number(median(obs[key] for obs in summaries))
            if scalar:
                value = row[scalar_control.FEATURE]
                scalar_inputs[token] = value
                values[token] = scalar_control.record(value)
            else:
                values[token] = row
        _check_repeated_signals(audits,root,plan_sha256)
        if scalar:
            packet = None
            packet_digest = write_once(root/scalar_control.AUDIT, {
                "schema":scalar_control.NAME, "plan_sha256":plan_sha256, "rows":values})
        else:
            packet = _anonymous_packet(plan,channels,values)
            packet_digest = _sha(packet)
        issue = {"plan_sha256":plan_sha256,"packet_sha256":packet_digest,"mapping":tokens,
                 "input_verification":plan["input_verification"]}
        if scalar:
            issue["processed_input_sha256"] = _sha(scalar_inputs)
        if rules:
            if audits.keys() != originals.keys():
                raise ValueError("incomplete clamp recomputation")
            private = dict(schema="custodian-threshold-runs/1",plan_sha256=plan_sha256,
                packet_sha256=issue["packet_sha256"],preprocessing_sha256=plan["preprocessing_sha256"],
                recordings=audits,verified_acquisition=False,passive_recomputed=False,
                algorithm_execution_verified=False,biological_validation=False)
            issue["clamp_audit_sha256"] = write_once(root/clamp.AUDIT,private)
        issue["nonce"] = token_hex(32)
        released = write_once(root/ISSUED,issue)
        write_once(ledger/ISSUED,{"issued_sha256":released})
        return packet
    except Exception as exc:
        write_once(root/"inputs.failed.json",{"plan_sha256":plan_sha256,"error":type(exc).__name__})
        raise


def _anonymous_packet(plan,channels,values):
    return {
        "schema":"anonymous-conditional-inputs/3", "seed":plan["seed"],
        "input_verification":plan["input_verification"],
        "declared_origin":plan["evidence_label"], "verified_origin":None,
        "biological_validation":False, "algorithm_execution_verified":False,
        "artifacts":{k:plan[k] for k in ALGORITHMS},
        "units":{f"{c.name}.{k}":c.units[k] for c in channels for k in c.features},
        "targets":{k:e["unit"] for k,e in plan["endpoints"].items()},
        "rows":{t:values[t] for t in sorted(values)},
    }


def prediction_response(packet: dict, predictions: Mapping, *, artifacts: dict[str,bytes]) -> dict:
    """Use immutable algorithm bytes supplied by the isolated predictor. Never open a path here."""
    if (packet.get("schema") != "anonymous-conditional-inputs/3" or type(artifacts) is not dict
            or set(artifacts) != set(ALGORITHMS) or any(type(v) is not bytes for v in artifacts.values())):
        raise ValueError("expected an anonymous packet and four frozen algorithm byte strings")
    preprocessing = artifacts["preprocessing_sha256"]
    actual = {k:sha256(v).hexdigest() for k,v in artifacts.items()}
    if actual != packet["artifacts"]:
        raise ValueError("algorithm version differs from plan")
    schema = json.loads(preprocessing).get("schema")
    names = {k.split(".")[0] for k in packet["units"]}
    levels = _levels(names,schema==clamp.SAMPLED_SCHEMA)
    if schema not in {clamp.SAMPLED_SCHEMA,clamp.SUMMARY_SCHEMA} or packet.get("input_verification")!=levels:
        raise ValueError("packet verification levels differ from the preprocessing artifact")
    return {"schema":"conditional-response/2", "packet_sha256":_sha(packet),"input_verification":levels,
            "seed":packet["seed"], "artifacts":actual, "predictions":dict(predictions)}


def _issued(ledger, root, plan, digest):
    _match(root/ACCESS, {"plan_sha256":digest}, False)
    issued = _read(root/ISSUED)
    _match(ledger/ISSUED, {"issued_sha256":_sha(issued)}, False)
    owners = list(issued["mapping"].values())
    if (issued.get("plan_sha256") != digest or len(owners) != len(set(owners))
            or set(owners) != set(plan["records"]) or (root/"inputs.failed.json").exists()):
        raise ValueError("conditional release provenance conflict")
    if (("clamp_pins" in plan) != ("clamp_audit_sha256" in issued)
            or issued.get("input_verification") != plan["input_verification"]):
        raise ValueError("clamp recomputation mode changed")
    if "clamp_pins" in plan:
        raw = _read(root/clamp.AUDIT)
        _match(root/clamp.AUDIT,raw,False)
        if (_sha(raw) != issued["clamp_audit_sha256"] or raw["plan_sha256"] != digest
                or raw["packet_sha256"] != issued["packet_sha256"]
                or raw["recordings"].keys() != plan["clamp_pins"].keys()):
            raise ValueError("private voltage-clamp evidence changed")
    return issued


def seal_predictions(registry: Registry, *, ledger: Path, custody: Custody,
                     plan_sha256: str, response: dict) -> dict[str, str]:
    """Receive one response for the combined anonymous roster before any unblinding."""
    return _seal(registry,ledger,custody,plan_sha256,response,scalar=False)


def run_scalar_control(registry: Registry, *, ledger: Path, custody: Custody,
                       plan_sha256: str, files: Mapping[str,Path]) -> dict[str,str]:
    """Return only split digests. No supplied forecasts or exported packet."""
    _issue(registry,ledger,custody,plan_sha256,files,None,scalar=True)
    return _seal(registry,ledger,custody,plan_sha256,None,scalar=True)


def _seal(registry, ledger, custody, plan_sha256, response, *, scalar):
    ledger, root = _layout(ledger,custody)
    with _ledger_guard(ledger,registry.sha256,initialize=False):
        plan, _ = _plan(ledger,custody,registry,plan_sha256)
        if scalar != (plan.get("execution") == scalar_control.NAME):
            raise ValueError("incompatible conditional execution mode")
        issued = _issued(ledger, root, plan, plan_sha256)
        if any((root/name).exists() for name in (BOUND,"inputs.submitted.json","protocol.json")):
            raise ValueError("conditional prediction already submitted")
        token = {"plan_sha256":plan_sha256, "issued_sha256":_sha(issued)}
        write_once(root/"inputs.submitted.json",token)
        try:
            if scalar:
                if response is not None:
                    raise ValueError("scalar control cannot accept external predictions")
                response = scalar_control.response(root,plan,issued)
            if (type(response) is not dict or set(response) !=
                    {"schema","packet_sha256","seed","artifacts","predictions","input_verification"}
                    or response["schema"] != "conditional-response/2"
                    or response["input_verification"] != plan["input_verification"]
                    or response["packet_sha256"] != issued["packet_sha256"]
                    or type(response["seed"]) is not int or response["seed"] != plan["seed"]
                    or response["artifacts"] != {k:plan[k] for k in ALGORITHMS}
                    or type(response["predictions"]) is not dict
                    or response["predictions"].keys() != issued["mapping"].keys()):
                raise ValueError("response does not match the frozen feature packet")
            by_split = {s:{name:{} for name in plan["endpoints"]} for s in plan["splits"]}
            for blind_id,values in response["predictions"].items():
                if type(values) is not dict or values.keys() != plan["endpoints"].keys():
                    raise ValueError("prediction endpoints differ from plan")
                owner = issued["mapping"][blind_id]
                split = registry.cohort.split_for(owner)
                for name,x in values.items():
                    by_split[split][name][owner] = _value(Endpoint(**plan["endpoints"][name]),x)
            binding = {**token, "response_sha256":_sha(response),
                       "input_verification":plan["input_verification"],
                       "predictions_sha256":{s:_sha(v) for s,v in by_split.items()},
                       "independent_custody_verified":False, "algorithm_execution_verified":False,
                       "biological_validation":False}
            bound = write_once(root/BOUND,binding)
        except Exception as exc:
            write_once(root/"inputs.prediction_failed.json",{**token,"error":type(exc).__name__})
            raise
    keys = {}
    for split,rows in by_split.items():
        keys[split] = freeze_holdout(
            registry, ledger=ledger, custody=custody, split=split, input_receipt_sha256=bound,
            endpoints=[Endpoint(**fields) for fields in plan["endpoints"].values()],
            uses=[DevelopmentUse(**use) for use in plan["uses"]],
            predictions=[Prediction(owner,name,x) for name,values in rows.items() for owner,x in values.items()],
            model_sha256=plan["model_sha256"], preprocessing_sha256=plan["preprocessing_sha256"],
            measurement_policy=SpikePolicy(**plan["measurement"]["settings"]),
            required_endpoints=plan["disclosure_policy"]["required_endpoints"],
        )
    return keys


def verify_binding(ledger, custody, payload, *, registry):
    """Both freezing and single-use disclosure must match the same protected receipt."""
    pinned = (ledger/PLAN).exists() or (custody is not None and (custody.location/PLAN).exists())
    digest = payload["input_receipt_sha256"]
    if not pinned and digest is None:
        return None, None
    if not pinned or digest is None:
        raise ValueError("missing protected conditional receipt or undeclared feature access")
    ledger, root = _layout(ledger, custody)
    binding = _read(root/BOUND)
    if _digest(digest) != _sha(binding):
        raise ValueError("conditional receipt changed")
    plan, matches = _plan(ledger,custody,registry,binding["plan_sha256"])
    issued = _issued(ledger, root, plan, binding["plan_sha256"])
    _match(root/"inputs.submitted.json",{"plan_sha256":_sha(plan),"issued_sha256":_sha(issued)},False)
    if (_sha(issued) != binding["issued_sha256"] or (root/"inputs.prediction_failed.json").exists()
            or plan["input_verification"] != binding["input_verification"]
            or any(plan[k] != payload[k] for k in ("uses","model_sha256","preprocessing_sha256",
                                                    "measurement","endpoints","evidence_label","disclosure_policy"))
            or _sha(payload["predictions"]) != binding["predictions_sha256"].get(payload["split"])):
        raise ValueError("prediction or declared use differs from the fixed input lineage")
    result = {k:plan[k] for k in ("outcome_pins","source_handoff","input_verification")}
    if plan.get("execution") == scalar_control.NAME:
        result["scalar_control"] = scalar_control.verify_predictions(root,plan,issued,binding,registry)
    return result, matches
