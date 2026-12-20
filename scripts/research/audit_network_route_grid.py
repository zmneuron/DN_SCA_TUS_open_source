"""Record the 13 missing delayed-route configurations, with no parameter search."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
import traceback

import numpy as np

import audit_network_route_history as origin
from network_artifacts import RESEARCH, context, fresh, index, save
from network_rescore import verify_inputs
from network_spike_support import gid_digest, require, validate_events

BASE = RESEARCH/"cycle_13"
DELAYED = BASE/"route_delay_01"
LEGACY = RESEARCH/"cycle_02/lat_v2"
LOCKS = {
    DELAYED: "c131f24d693408ef9cc49a75e303d8a47556857916f3ac51c05e1589ea547382",
    LEGACY: "2e1b9e5ca4f8eb997997a06b3f76a831532710b74c84eba99630756ce35943ca",
}
PARAMS = ("effective_cells_sha256", "effective_synapses_sha256", "topology_sha256", "structure_seed")
ARMS = ("sham", "direct", "mf")
METHODS = ("euler", "exponential_midpoint")
STEPS = (100, 50, 25)


def prior_events(us, ref):
    path = LEGACY/f"intact_rest_20261219_{us/1000}_5000.npz"
    wrapper = json.loads(path.with_suffix(".json").read_bytes())
    r = wrapper["receipt"]
    require(wrapper["key"] == "intact" and not wrapper["driven"] and
            (r["dt_ms"], r["mode"], r["exchange_ms"], r["seed"], r["duration_ms"]) ==
            (us/1000, "MP", .5, 20261219, 5000.) and
            r["condition"] == "D_sham" and r["tus_route"] == "sham" and
            r["disease_profile"] == "SCA_unspecified" and r["disease_status"] == "unparameterized_neutral"
            and r["animal_count"] == 0 and not r["biological_validation"] and
            r["behavior"]["incomplete"] and r["behavior"]["valid_steps"] == 0 and
            all(r["graph"][k] == ref["graph"][k] for k in PARAMS) and
            all(not r["overrides"][k] for k in ("pathways", "intrinsic")) and
            r["external_input_sha256"] == sha256(bytes(29*8*10_000)).hexdigest(), "legacy control")
    with np.load(path, allow_pickle=False) as z:
        e = z["events"]
    validate_events(e, 2576, 5_000_000//us, r["spike_sha256"])
    return path, e[e[:, 0] <= 2_180_000//us]


def design():
    for path, digest in LOCKS.items():
        verify_inputs(path, digest)
    ref = json.loads((DELAYED/"100_sham/receipt.json").read_bytes())
    old = {us: prior_events(us, ref) for us in STEPS}
    with np.load(DELAYED/"100_sham/raw.npz", allow_pickle=False) as z:
        require(np.array_equal(old[100][1], z["events"]), "archived primary comparison")
    rows = []
    for method in METHODS:
        for us in STEPS:
            for name in ARMS:
                prior = None
                if method == "euler":
                    if us == 100:
                        prior = str((DELAYED/("100_"+name)).relative_to(RESEARCH))
                    elif name == "sham":
                        prior = str(old[us][0].relative_to(RESEARCH))
                rows.append(dict(tag=f"{method}_{us:03d}_{name}", solver=method,
                                 step_us=us, arm=name, source=prior))
    require(len(set(r["tag"] for r in rows)) == 18 and sum(not r["source"] for r in rows) == 13,
            "design size")
    return rows, {str(us):gid_digest(e) for us, (_, e) in old.items()}


def execute(out, row):
    require(row["source"] is None and row["solver"] in METHODS and row["step_us"] in STEPS
            and row["arm"] in ARMS, "invalid new case")
    folder = fresh(out/row["tag"])
    dt = row["step_us"]/1000
    runner = origin.FullNetworkRunner(origin.build_default_manifest(), seed=origin.SEED, mode="MP",
        dt_ms=dt, exchange_ms=.5, membrane_solver=row["solver"])
    rec, events = origin.run_arm(folder, runner, row["arm"], dt, prefix=2000.)
    require(rec["numerics"]["membrane_solver"] == row["solver"] and
            rec["disease_status"] == "unparameterized_neutral" and not rec["animal_count"]
            and not rec["biological_validation"] and rec["behavior"]["incomplete"]
            and rec["behavior"]["valid_steps"] == 0, "record state")
    earlier = events[events[:, 0] <= 2_020_000//row["step_us"]]
    return dict(complete=True, stimulus_preceding_sha256=gid_digest(earlier), n_events=len(events),
                event_sha256=gid_digest(events), calls=rec["exposure_delivery"]["native_injection_count"])


def main(out, workers):
    rows, old = design()
    files = (__file__, origin.__file__, origin.EARLY, BASE/"route_grid_protocol.md",
             BASE/"route_onset_protocol.md", BASE/"route_native_protocol.md",
             Path(__file__).with_name("network_rescore.py"), Path(__file__).with_name("network_spike_support.py"),
             *(p/"sha256.json" for p in LOCKS))
    inputs = context(*files)
    save(out/"design.json", dict(inputs, rows=rows, historical_prefixes=old, workers=workers,
                                gate="A", seed=origin.SEED, mode="MP", prefix_ms=2000, stop_ms=2180))
    done = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(execute, out, r):r["tag"] for r in rows if r["source"] is None}
        for job in as_completed(jobs):
            tag = jobs[job]
            try:
                result = job.result()
            except Exception:
                result = dict(complete=False, failure=traceback.format_exc())
            save(out/(tag+".json"), result)
            done[tag] = result
            print(tag, result["complete"], result.get("failure", ""), flush=True)
    total = sum(r["complete"] for r in done.values())
    stable = inputs == context(*files)
    save(out/"receipt.json", dict(inputs, new_complete=total, requested=13, existing=5,
        results=dict(sorted(done.items())), unchanged=stable, independent_recalculation=False,
        biological_effect_inferred=False))
    index(out)
    print("new", total, "reused", 5, "source unchanged", stable)
    return int(total != 13 or not stable)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--workers", default=3, type=int, choices=range(1, 5))
    args = parser.parse_args()
    raise SystemExit(main(fresh(args.output), args.workers))
