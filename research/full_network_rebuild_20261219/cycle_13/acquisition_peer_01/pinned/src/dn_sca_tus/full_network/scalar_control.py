"""Synthetic, nonphysiological scalar check for the conditional prediction ledger.

The arithmetic only tests row isolation. A correct sealed relation says nothing
about biological prediction, acquisition provenance or external code execution.
"""
from fractions import Fraction
from hashlib import sha256
import math
from pathlib import Path

from . import clamp
from .cohort import _encode, _sha
from .custody import _match, _read

NAME = "synthetic-scalar-control/1"
AUDIT = "inputs.scalar.json"
FEATURE = "passive.input_resistance"
TARGET = "firing_rate_hz"


def pins():
    """Only installed code and constants. Never resolve an algorithm path from input."""
    artifacts = {
        "code_sha256": Path(__file__).read_bytes(),
        "model_sha256": _encode(dict(schema=NAME, input=FEATURE, unit="MOhm",
                                     output=TARGET, label="arithmetic_only")),
        "parameters_sha256": _encode(dict(divisor=20, fitted=False)),
        "preprocessing_sha256": clamp.summary_preprocessing_bytes(),
    }
    return {k:sha256(b).hexdigest() for k,b in artifacts.items()}


def validate_plan(plan):
    channels = plan["channels"]
    if (plan.get("execution") != NAME or plan["evidence_label"] != "synthetic"
            or plan["measurement"]["settings"]["preparation"] != "synthetic"
            or plan["uses"] or len(channels) != 1 or channels[0]["name"] != "passive"
            or tuple(channels[0]["features"]) != ("input_resistance",)
            or set(plan["endpoints"]) != {TARGET} or plan["endpoints"][TARGET]["unit"] != "Hz"
            or plan["input_verification"] != {"passive":"summary_only"} or "clamp_pins" in plan):
        raise ValueError("scalar control requires one synthetic passive input and one target")
    if any(plan[k] != v for k,v in pins().items()):
        raise ValueError("scalar control source or parameters changed")


def predict(x):
    """No roster, identifier, seed or callable is accepted by the arithmetic."""
    if type(x) is not float or not math.isfinite(x) or x <= 0:
        raise ValueError("expected a positive scalar")
    return x/20.


def _recompute(x, y):
    if (type(x) is not float or type(y) is not float
            or not math.isfinite(x) or not math.isfinite(y) or x <= 0 or y <= 0
            or y != float(Fraction.from_float(x)/20)):
        raise ValueError("scalar control arithmetic mismatch")


def record(value):
    result = predict(value)
    _recompute(value,result)
    return {"x":value,"y":result}


def response(root, plan, issued):
    """Re-read the private result and check the exact relation without running the predictor."""
    validate_plan(plan)
    trace = _read(root/AUDIT)
    _match(root/AUDIT,trace,False)
    if (set(trace) != {"schema","plan_sha256","rows"} or trace["schema"] != NAME
            or trace["plan_sha256"] != _sha(plan)
            or issued.get("packet_sha256") != _sha(trace) or type(trace["rows"]) is not dict
            or trace["rows"].keys() != issued["mapping"].keys()):
        raise ValueError("scalar control trace or input roster changed")
    results = {}
    for token, row in trace["rows"].items():
        if type(row) is not dict or set(row) != {"x","y"}:
            raise ValueError("unexpected scalar control fields")
        _recompute(row["x"],row["y"])
        results[token] = {TARGET:row["y"]}
    if _sha({k:v["x"] for k,v in trace["rows"].items()}) != issued.get("processed_input_sha256"):
        raise ValueError("scalar control differs from the measured medians")
    return {"schema":"conditional-response/2", "packet_sha256":_sha(trace),
            "input_verification":plan["input_verification"], "seed":plan["seed"],
            "artifacts":pins(), "predictions":results}


def verify_predictions(root, plan, issued, binding, registry):
    checked = response(root, plan, issued)
    by_split = {s:{TARGET:{}} for s in plan["splits"]}
    for token, owner in issued["mapping"].items():
        split = registry.cohort.split_for(owner)
        by_split[split][TARGET][owner] = checked["predictions"][token][TARGET]
    if (binding.get("response_sha256") != _sha(checked)
            or binding.get("predictions_sha256") != {s:_sha(v) for s,v in by_split.items()}):
        raise ValueError("scalar control differs from the sealed predictions")
    return {"schema":NAME, "trace_sha256":issued["packet_sha256"],
            "scalar_relation_recomputed":True, "external_packet_released":False,
            "physiological_model":False, "independent_source_verified":False}
