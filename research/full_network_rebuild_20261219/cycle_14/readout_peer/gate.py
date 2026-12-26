"""Candidate acceptance checks. This gate is expected to exit 1 on the audited baseline."""
import json
import math
import sys
from unittest.mock import patch

import numpy as np
import audit as a

checks = []


def add(group, case, ok, actual):
    checks.append(a.clean(dict(group=group, case=case, passed=bool(ok), actual=actual)))


def should_reject(group, case, call):
    try:
        call()
    except (ValueError, TypeError, RuntimeError, FloatingPointError) as error:
        add(group, case, True, type(error).__name__)
    else:
        add(group, case, False, "accepted")


def main():
    def no_simulation(*args, **kwargs):
        raise AssertionError("running the model is outside the audit")
    with (patch.object(a.neural, "_library", side_effect=no_simulation) as lib,
          patch.object(a.runner.FullNetworkRunner, "__init__", side_effect=no_simulation) as init,
          patch.object(a.runner.FullNetworkRunner, "run_raw", side_effect=no_simulation) as run):
        for high in (11, 31):
            trains, _ = a.synthetic_events(high)
            r = a.exchange(trains)
            s = r["interval_support"]["populations"][a.LAT]
            v = [level["settings"][0]["cv2"]["interaction"] for level in s["levels"].values()]
            rev = s["screens"]["cv2"]["interaction"]["threshold_reversal_in_any_setting"]
            target = [0., 0., None if high == 11 else 0.]
            add("arithmetic", "copied_" + str(high),
                r["interaction"] == 0 and v == target and not rev,
                dict(headline=r["interaction"], by_k=v, reversal=rev))
        for name, u in [("tiny", math.nextafter(1., 2.)), ("ordinary", 1.5), ("zero", 1.)]:
            x = a.ep.effects(dict(DD=1., UD=1., DU=1., UU=u))
            add("arithmetic", name, x["interaction"] == u-1., x["interaction"])
        vals = a.ep.effects(dict(DD=1., UD=math.nan, DU=2., UU=3.))
        add("arithmetic", "missing", math.isnan(vals["interaction"]) and vals["delta_total"] == 2.,
            vals["interaction"])
        for dt in (.1, .05, .025, .06):
            lim = int(a.Fraction(100) // a.Fraction(str(dt)))
            for plus in (0, 1, 2):
                w = lim + plus
                raw = a.mkraw([(1, 0), (w, 0)], n=1, end=w, dt=dt)
                z = a.ep.cell_endpoints(raw)
                pair = [float(z[m][0]) for m in a.METRICS[-2:]]
                add("strict_observability", f"{dt}_{plus}", all(
                    math.isnan(v) if plus < 2 else v == 1. for v in pair), pair)
        one = [(1, 1582), (1001, 1582)]
        r = a.exchange(dict(DD=one, DU=one), metric="long_pause_fraction", duration=100.1, block=.1)
        add("strict_observability", "common_empty", r["readout_scope"]["n_common"] == 0
            and not r["readout_scope"]["comparable_as_same_cells"] and r["delta_total"] is None,
            dict(n=r["readout_scope"]["n_common"], delta=r["delta_total"]))
        base = a.mkraw([(100, 0), (200, 0), (400, 0)])
        for field in ("spike_times", "spike_ids"):
            masked = np.ma.array(base[field], mask=[0, 1, 0])
            should_reject("external", "mask_" + field,
                          lambda: a.ep.cell_endpoints(dict(base, **{field: masked})))
        should_reject("external", "bool_mixed",
                      lambda: a.ep.cell_endpoints(dict(base, spike_ids=[0, True, 0])))
        should_reject("external", "mask_roster", lambda: a.ep.roster(
            dict(base, population_gids=dict(A=np.ma.array([0,1,2], mask=[1,0,0])))))
        for label, counts, gids in [("nan", [0, np.nan, 3], [0, 1, 2]),
                                    ("negative", [0,-1,3], [0,1,2]),
                                    ("negative_gid", [0,1,3], [-1,1,2]),
                                    ("dup", [0,1,3], [0,2,2])]:
            states = {s:dict(spike_count=np.asarray(counts)) for s in a.STATES}
            should_reject("external","decompose_" + label,
                          lambda: a.ep.decompose_cells(states, dict(total=np.asarray(gids))))
        for fault in ("wrong_raw_duration", "wrong_grid_rescaled_times", "all_consistent_swap",
                      "masked_event_id", "masked_population", "wrong_population_count",
                      "wrong_optional_count", "event_removed", "one_swap"):
            should_reject("after_runner", fault, lambda: a.exchange(trains, fault=fault))
        assert lib.call_count == init.call_count == run.call_count == 0
    data = dict(checks=checks, total=len(checks), passed=sum(c["passed"] for c in checks),
                failed=sum(not c["passed"] for c in checks))
    (a.OUT/"gate.json").write_text(json.dumps(data, allow_nan=False, indent=2, sort_keys=True)+"\n")
    print(json.dumps({k:v for k,v in data.items() if k!="checks"}, sort_keys=True))
    return int(data["failed"] > 0)


if __name__ == "__main__":
    sys.exit(main())
