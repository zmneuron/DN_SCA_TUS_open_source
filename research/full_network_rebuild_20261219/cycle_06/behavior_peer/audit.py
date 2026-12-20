"""Independent synthetic counterexamples to dbb41501. Execute via reproduce.sh only."""
from collections import defaultdict, deque
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
import subprocess
import sys

import numpy as np
import pytest

from dn_sca_tus.full_network import (
    BodyTrace, BodyTraceRecord, DiseaseProfile, FullNetworkRunner, build_default_manifest,
    load_body_trace, split_body_trace, summarize_behavior, summarize_body_trace,
)
from dn_sca_tus.full_network.cohort import Animal, Cohort
from healthy_mouse_closed_loop_precise.model.body import Body
from healthy_mouse_closed_loop_precise.model.protocol import ContactTracker


REVISION = "dbb4150108a530cdba53fec6e91cdac3d7ac519e"
LIMBS = ("LF", "RF", "LH", "RH")
SEED = 5


def digest(data):
    return sha256(data).hexdigest()


def save(filename, data):
    with Path(filename).open("x", encoding="utf-8") as out:
        json.dump(data, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")


def event(label, when, **extra):
    return dict(event=label, time_s=when, **extra)


def event_probes():
    trials = {
        "empty": [],
        "offset": [event("start", 10), event("complete", 14)],
        "forepaw_and_orphan_duplicate": [
            event("step", 1, limb="LF", scorable=False),
            event("slip", 1.2, limb="RH", step_id=7),
            event("slip", 1.2, limb="RH", step_id=7),
        ],
        "incompatible_outcomes": [
            event("refused", 1), event("fall", 2), event("complete", 3),
            event("failure", 3.5), event("step", 4),
        ],
        "mixed_animals_phases": [
            event("start", 10, animal_id="A", phase="pre"),
            event("complete", 16, animal_id="A", phase="pre", speed_cm_s=4),
            event("complete", 4, animal_id="B", phase="post", speed_cm_s=8),
        ],
        "negative_speed": [event("complete", 4, speed_cm_s=-4)],
        "unsupported_label": [event("failure", 2), event("complete", 3)],
    }
    out = {name: {"input": rows, "reported": asdict(summarize_behavior(rows))}
           for name, rows in trials.items()}
    runner = FullNetworkRunner(build_default_manifest(), seed=SEED)
    paired = {}
    for name in ("empty", "offset"):
        r = runner.run("H_sham", duration_ms=20., behavior_events=trials[name])
        paired[name] = {key: getattr(r, key) for key in (
            "condition", "seed", "duration_ms", "external_input_sha256", "spike_sha256",
            "n_spikes", "behavior", "animal_count", "biological_validation",
        )}
    return out, paired


def body_probes():
    data = ("animal_id,time_s,limb,position_cm,velocity_cm_s,contact,trial_id,phase\n"
            "A,2,LH,1,0,0,T1,pre\nA,1,LH,1,0,0,T1,pre\n"
            "A,1,LH,1,0,0,T1,pre\nB,0,LH,3,12,1,T2,post\n")
    path = Path("synthetic_mixed.csv")
    path.write_text(data)
    # This intentionally invalid label is a negative test. All records are artificial.
    trace = load_body_trace(path, evidence_label="animal-confirmatory")
    aliases = BodyTrace(tuple(BodyTraceRecord(k, t, "LH", 1, 2, 1)
                              for k, t in (("A01", 0.), ("a01", .1))), "synthetic", "synthetic")
    legacy = split_body_trace(aliases, {"A01": "train", "a01": "held_out"})
    cohort = Cohort((Animal("A01", "L01", "train", "D_sham", "B01"),))
    normalized = cohort.partition(aliases.records)
    pilot = Cohort((Animal("A01", "L01", "pilot", "D_sham", "B01"),))
    pilot_error = None
    try:
        split_body_trace(aliases, pilot)
    except ValueError as exc:
        pilot_error = str(exc)
    return {
        "synthetic_input": data.splitlines(),
        "untrusted_label_injection_test_only": summarize_body_trace(trace),
        "legacy_alias_partition": {s: [x.animal_id for x in v.records] for s, v in legacy.items()},
        "cohort_partition": {s: [x.animal_id for x in v] for s, v in normalized.items()},
        "legacy_pilot_error": pilot_error,
    }


def reachable(adjacency, starts):
    visited = set(starts)
    queue = deque(visited)
    while queue:
        for neighbor in adjacency[queue.popleft()]:
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(neighbor)
    return visited


def graph_probes():
    runner = FullNetworkRunner(build_default_manifest(), seed=SEED)
    net = runner._backend({})  # Also executes the manifest comparison.
    try:
        def group(pop, limb=None, muscle=None):
            return {c["gid"] for c in net.cells if c["population"] == pop
                    and (limb is None or c["limb"] == limb)
                    and (muscle is None or c["muscle"] == muscle)}

        lat = group("Lat_E_L")
        mn = {limb: group("MN", limb) for limb in LIMBS}
        spin = {limb: group("SpIN", limb) for limb in LIMBS}
        groups = {**{"MN_" + limb: mn[limb] for limb in LIMBS},
                  **{p: group(p) for p in ("Lat_E_L", "IPN_L", "RF_BS", "VL_R", "CFA_L5ET_R")}}
        result = {
            "gid_count": len(net.cells), "registered_edges": len(net.edges),
            "graph_binary_sha256_int32_le": digest(net.edges.astype("<i4").tobytes()),
            "n_lat": len(lat), "structure_seed": int(runner.manifest.seed),
            "targets": {l: {"MN": len(mn[l]), "SpIN": len(spin[l])} for l in LIMBS},
        }
        for label, accepted in (("nonzero_all_receptors", {"EX", "SLOW", "LATIN", "IN"}),
                                ("excitatory_only", {"EX", "SLOW", "LATIN"})):
            active = np.array([p["peak_nS"] > 0 and p["receptor"] in accepted for p in net.pathways])
            edges = net.edges[active[net.edges[:, 2]]]
            adj = defaultdict(list)
            for src, dst in edges[:, :2]:
                adj[int(src)].append(int(dst))
            lat_targets = reachable(adj, lat)
            ipn_targets = reachable(adj, group("IPN_L"))
            result[label] = {
                "edges": len(edges),
                "from_Lat_MN": {l: len(lat_targets & mn[l]) for l in LIMBS},
                "from_Lat_SpIN": {l: len(lat_targets & spin[l]) for l in LIMBS},
                "from_Lat_MN_muscles": {
                    m: len(lat_targets & group("MN", muscle=m))
                    for m in ("protract", "retract", "flex", "extend")
                },
                "from_IPN_MN": {l: len(ipn_targets & mn[l]) for l in LIMBS},
                "afferent_projections": {},
            }
            for sense in ("Ia", "Skin"):
                projections = result[label]["afferent_projections"][sense] = {}
                for limb in LIMBS:
                    starts = group(sense, limb)
                    targets = reachable(adj, starts)
                    projections[limb] = {
                        "source_cells": len(starts), "to_Lat": len(targets & lat),
                        "to_own_MN": len(targets & mn[limb]), "to_own_SpIN": len(targets & spin[limb]),
                    }
        return result, groups
    finally:
        net.close()


def bias_probe(groups):
    def drive(t):
        phase = np.pi * np.array([0., 1., 1., 0.]) + 2 * np.pi * t / 500.
        return phase, 1., np.zeros((4, 4)), np.zeros(4)

    conditions = {}
    events = {}
    for bias in (185, 250):
        profile = DiseaseProfile("Lat_bias_probe", {}, "hypothesis", {"Lat_E_L": {"bias_pA": bias}})
        runner = FullNetworkRunner(build_default_manifest(), seed=SEED,
                                   disease_profiles={"SCA_unspecified": profile})
        receipt, raw = runner.run_raw("D_sham", duration_ms=500., input_provider=drive)
        row = {key: getattr(receipt, key) for key in (
            "seed", "condition", "duration_ms", "dt_ms", "exchange_ms", "external_input_sha256",
            "spike_sha256", "overrides", "biological_validation", "animal_count",
        )}
        conditions[str(bias)] = row
        table = events[bias] = {}
        for name, gids in groups.items():
            mask = np.isin(raw["spike_ids"], sorted(gids))
            table[name] = np.column_stack((raw["spike_times"][mask], raw["spike_ids"][mask]))
    return {
        "scope": "synthetic Lat bias perturbation only, no TUS, common 2 Hz phase, zero sensory drive",
        "runs": conditions,
        "groups": {
            name: {
                "count_185": len(events[185][name]), "count_250": len(events[250][name]),
                "identical_times_and_gids": bool(np.array_equal(events[185][name], events[250][name])),
            } for name in groups
        },
    }


def wheel_probes():
    empty = np.zeros((4, 4), dtype=int)
    result = {}
    for speed in (0., 74.9):
        body = Body()
        obs = body.observe()
        transitions = np.zeros(4, dtype=int)
        maximum = 0.
        for _ in range(2000):
            previous = obs["contact"]
            obs = body.advance(.5, empty, speed)
            transitions += obs["contact"] & ~previous
            maximum = max(maximum, np.max(obs["activation"]))
        result[str(speed)] = {
            "duration_ms": obs["time_ms"], "command_mm_s": speed, "wheel_mm": obs["wheel_mm"],
            "contact_rising_edges": transitions.tolist(), "max_activation": float(maximum),
        }
    cfg = json.loads(Path("healthy_mouse_closed_loop_precise/model/config/model.json").read_text())
    for name, flags in (("hind_only", [False, False, True, True]),
                        ("left_fore_only", [True, False, False, False])):
        tracker = ContactTracker(cfg, .5)
        for index in range(21):  # ten elapsed milliseconds, inclusive endpoints
            tracker.update(index, dict(contact=flags, rung_id=[1]*4, x_mm=[0]*4, wheel_mm=0))
        result[name] = {"elapsed_ms": 10, "confirmed": len(tracker.confirmed)}
    return result


def main():
    if (sys.argv[1:] != [REVISION] or not Path.cwd().name.startswith("dn_behavior_dbb41501.")
            or Path.cwd().parent != Path("/tmp")):
        raise SystemExit("Run bash reproduce.sh to analyze the pinned archive in an isolated /tmp directory.")
    files = [p for folder in ("src", "healthy_mouse_closed_loop_precise", "tests", "docs", "research")
             for p in Path(folder).rglob("*") if p.is_file()]
    save("source_sha256.json", {
        "commit": REVISION, "archive_files": {str(p): digest(p.read_bytes()) for p in files},
        "probe_sha256": digest(Path(__file__).read_bytes()),
    })
    passed = re.search(r"(\d+) passed", Path("selected_tests.txt").read_text())
    if not passed or int(passed.group(1)) != 7:
        raise RuntimeError("Unexpected selected test inventory")
    events, paired = event_probes()
    graph, groups = graph_probes()
    save("results.json", {
        "commit": REVISION, "evidence_label": "synthetic", "animal_count": 0,
        "biological_validation": False, "closed_loop": False, "behavior_validation": False,
        "selected_existing_tests_passed": int(passed.group(1)),
        "event_cases": events, "fixed_neural_run_changed_annotations": paired,
        "body_import_and_split": body_probes(), "directed_graph": graph,
        "paired_perturbation": bias_probe(groups), "legacy_wheel": wheel_probes(),
    })
    save("environment.json", {
        "python": sys.version, "executable": sys.executable, "numpy": np.__version__,
        "pytest": pytest.__version__, "platform": platform.platform(),
        "compiler": subprocess.check_output(["cc", "--version"], text=True).splitlines()[0],
    })


if __name__ == "__main__":
    main()
