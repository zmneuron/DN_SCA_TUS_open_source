"""Independent, read-only source/graph checks at the pinned commit. No model import.
Run from the worktree root with python3 -IB .../verify_mf_origin.py [--check].
Only the two evidence files next to this script are written in generation mode.
"""
import ast
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys

import h5py
import numpy as np

ROOT = Path("/root/work/DN_SCA_TUS_full_network_rebuild")
OUT = ROOT / "research/full_network_rebuild_20261219/cycle_11/mf_peer"
REV = "a5de3c23f8f5e753cb42b97bf596347131f03ddf"
BACK = "src/dn_sca_tus/full_network/backend/"
MOD = "src/dn_sca_tus/full_network/"
OLD = ["healthy_mouse_closed_loop", "healthy_mouse_closed_loop_precise"]
DIRECT = "mossy_fibers_to_purkinje"
WORKER = "research/modeling_revision_execution_v1/full_network_smoke/20261011T084316Z-mainline-normal_v2_candidate/data/input_scaffold.hdf5"
REGISTRY = "assets/scaffolds/dentate_nucleus_normal_v2.hdf5"
CHECK = sys.argv[1:] == ["--check"]
if (not __debug__ or sys.argv[1:] not in ([], ["--check"]) or Path.cwd() != ROOT
        or OUT != Path(__file__).resolve().parent):
    raise SystemExit("Require designated root, script location and enabled assertions.")
sources = {}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, revision=REV):
    assert not Path(path).is_absolute() and not {"raw", ".."} & set(Path(path).parts)
    key = revision + ":" + path
    data = subprocess.check_output(["git", "--no-optional-locks", "cat-file", "blob", key], cwd=ROOT)
    sources[key] = sha(data)
    return data


def literals(path):
    return {s.targets[0].id: ast.literal_eval(s.value)
            for s in ast.parse(read(path)).body
            if isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name)
            and s.targets[0].id in {"FROZEN", "SOURCE_SHA256", "ALIASES", "POPULATIONS", "PORTS"}}


def differences(x, y, path=""):
    if x == y:
        return []
    if isinstance(x, dict) and isinstance(y, dict):
        return [p for k in sorted(set(x) | set(y))
                for p in differences(x.get(k), y.get(k), path + "/" + k)]
    if isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
        return [p for i, (a, b) in enumerate(zip(x, y))
                for p in differences(a, b, path + "/" + str(i))]
    return [path]


def yaml_extract(path):
    # Only the two fixed, uniquely named fragments, without evaluating YAML tags.
    text = read(path).decode().replace("\r\n", "\n")
    def block(n):
        matches = re.findall(r"^" + " "*n + DIRECT + r":\n((?:^" + " "*(n+1) + r".*\n)+)", text, re.M)
        assert len(matches) == 1
        return matches[0]
    conn = block(2)
    assert "indegree: 35\n" in conn and "bsb.connectivity.FixedIndegree" in conn
    assert re.search(r"postsynaptic:.*?- purkinje_cell.*?presynaptic:.*?- mossy_fibers", conn, re.S)
    params = dict(re.findall(r"^\s*(?:- )?(\w+): +([^\n]+)$", block(6), re.M))
    assert params.pop("model") == "tsodyks2_synapse"
    assert not re.search(r"granule|golgi|basket|stellate|glomerulus", text, re.I)
    return {k: float(v) for k, v in params.items()}


def hdf_addresses(data, archive, provenance):
    """Reconstruct in- and outgoing soma addresses using only HDF5 chunk metadata."""
    out = {}
    with h5py.File(io.BytesIO(data), "r") as f:
        configs = [json.loads(d[()]) for d in f["files"].values()
                   if json.loads(d.attrs.get("meta", "{}")).get("active_config") is True]
        assert len(configs) == 1
        config = configs[0]
        assert set(f["connectivity"]) == {i["bsb_path"] for i in provenance["paths"].values()}
        offsets, sizes = {}, {}
        for name, group in f["placement"].items():
            counts = json.loads(group.attrs["chunks"])
            pos = 0
            for k in sorted(counts, key=int):
                offsets[name, k] = pos
                sizes[name, k] = counts[k]
                pos += counts[k]
            assert pos == group.attrs["len"] == provenance["populations"][name]
        for alias, spec in provenance["paths"].items():
            conn = f["connectivity"][spec["bsb_path"]]
            pre, post = conn.attrs["pre"], conn.attrs["post"]
            ref = archive[alias].astype("<i4")
            assert len(ref) == int(conn.attrs["len"]) == spec["n"]
            assert sha(ref.tobytes()) == spec["sha256_pair_array"]
            checks = {}
            for direction in ("inc", "out"):
                local, remote = (post, pre) if direction == "inc" else (pre, post)
                blocks = []
                for key in sorted(conn[direction], key=int):
                    g = conn[direction][key]
                    a = g["local_locs"][:, 0].astype(np.int64)
                    b = g["global_locs"][:, 0].astype(np.int64)
                    assert np.all((0 <= a) & (a < sizes[local, key]))
                    a += offsets[local, key]
                    starts = sorted((int(v), k) for k, v in g.attrs.items() if k.isdigit())
                    assert starts[0][0] == 0
                    for (lo, other), (hi, _) in zip(starts, starts[1:]+[(len(b), None)]):
                        assert np.all((0 <= b[lo:hi]) & (b[lo:hi] < sizes[remote, other]))
                        b[lo:hi] += offsets[remote, other]
                    blocks.append(np.column_stack((b, a) if direction == "inc" else (a, b)))
                pairs = np.concatenate(blocks).astype("<i4")
                sort = lambda p: p[np.lexsort((p[:, 1], p[:, 0]))]
                assert np.array_equal(sort(pairs), sort(ref)), (direction, alias)
                checks[direction + "_same_order"] = bool(np.array_equal(pairs, ref))
            out[alias] = {"n": len(ref), "both_multisets_equal": True, **checks}
        assert out["mf_pc"]["inc_same_order"] and out["mf_pc"]["out_same_order"]
        return config, {"sha256": sha(data), "bsb": str(f.attrs["bsb_version"]),
                        "all_directions": out, "PC_chunk_offsets": {
                            k: v for (name, k), v in offsets.items() if name == "purkinje_cell"}}


def static_graph(cfg, par, archive):
    """Independent topology enumeration, no C, membrane, spikes, events or solver."""
    constants = literals(BACK + "neural.py")
    counts = {r["name"]: r["count"] for r in cfg["populations"]}
    assert tuple(counts) == constants["POPULATIONS"]
    assert counts == {k: v[0] for k, v in par["populations"].items()}
    groups = {}
    limb, muscle = [], []
    for name, n in counts.items():
        groups[name] = np.arange(len(limb), len(limb)+n)
        for i in range(n):
            if name in ("SpIN", "MN", "Ia"):
                leg, pool = divmod(i // (n//16), 4)
            elif name == "Skin":
                leg, pool = divmod(i // (n//8), 2)
            elif name == "MF_L":
                leg, pool = 0, i % 4
            else:
                leg, pool = -1, -1
            limb.append(leg)
            muscle.append(pool)
    rng = np.random.default_rng(np.random.SeedSequence(cfg["seed"], spawn_key=(1,)))
    selected = np.sort(rng.choice(groups["Lat_E_L"], 64, replace=False))
    mask = np.zeros(len(limb), dtype=np.uint8)
    mask[selected] = 1
    assert sha(mask.tobytes()) == cfg["projection_mask_sha256"]
    all_paths = {**par["scaffold_paths"], **par["new_paths"]}
    assert list(all_paths) == [r["backend_name"] for r in cfg["pathways"]]
    rows, graph, summaries = [], {}, {}
    for pid, r in enumerate(cfg["pathways"]):
        key, src, dst = r["backend_name"], r["source"], r["target"]
        p = all_paths[key]
        assert p[:2] == [src, dst] and p[3:6] == [r["port"], r["delay_ms"], r["peak_nS"]]
        if key in par["scaffold_paths"]:
            assert r["pair_key"] == p[2] and r["source_status"] == "registered_BSB_scaffold"
            pairs = archive[p[2]].astype("<i4")
            assert sha(pairs.tobytes()) == r["pair_sha256"]
        else:
            assert r["indegree"] == p[2] and r["mask"] == p[6]
            assert r["source_status"] == "engineering_closed_loop"
            choices = groups[src]
            collected = []
            for target in groups[dst]:
                if r["mask"] == "left_flex" and (limb[target] != 0 or muscle[target] not in (0, 2)):
                    continue
                if r["mask"] == "candidate_projection":
                    choices = selected
                elif r["mask"] == "LF":
                    choices = [i for i in groups[src] if limb[i] == 0]
                elif r["mask"] in ("homonymous", "limb"):
                    choices = [i for i in groups[src] if limb[i] == limb[target]
                               and (r["mask"] == "limb" or muscle[i] == muscle[target])]
                else:
                    assert r["mask"] in ("all", "left_flex")
                possible = [i for i in choices if i != target]
                chosen = rng.choice(possible, r["indegree"], replace=False)
                collected.extend((i-groups[src][0], target-groups[dst][0]) for i in chosen)
            pairs = np.array(collected, dtype="<i4")
        assert len(pairs) == r["edge_count"]
        port = constants["PORTS"].index(r["port"])
        rows.extend((int(i+groups[src][0]), int(j+groups[dst][0]), pid, port) for i, j in pairs)
        if src in list(counts)[:6] or dst in list(counts)[:6]:
            mat = np.zeros((counts[src], counts[dst]), dtype=np.int32)
            np.add.at(mat, (pairs[:, 0], pairs[:, 1]), 1)
            graph[key] = mat
            summaries[key] = {**r, "per_target_min_max": extent(mat.sum(axis=0)),
                              "per_source_min_max": extent(mat.sum(axis=1)),
                              "distinct_sources": int(np.any(mat, axis=1).sum()),
                              "distinct_targets": int(np.any(mat, axis=0).sum())}
    rows.sort(key=lambda x: (x[0], x[2], x[1]))
    graph_hash = sha(np.array(rows, dtype="<i4").tobytes())
    assert graph_hash == cfg["default_graph_sha256"], graph_hash
    assert len(rows) == cfg["dynamic_backend_edges"]
    return graph, {"seed": cfg["seed"], "topology_sha256": graph_hash, "n_rows": len(rows),
                   "n_paths": len(all_paths), "n_core": len(par["scaffold_paths"]),
                   "n_core_rows": sum(len(archive[name]) for name in archive.files),
                   "zero_weight_paths": [r["name"] for r in cfg["pathways"] if not r["peak_nS"]],
                   "local_pathways": summaries}


def extent(vector):
    return [int(np.min(vector)), int(np.max(vector))]


def overlap(graph):
    d = graph[DIRECT] > 0
    mf = graph["MF_to_Granule"]
    gr = graph["Granule_to_PC"]
    via = mf @ gr
    assert int(d.sum()) == 12600 and (d.sum(axis=0) == 35).all()
    assert (mf.sum(axis=0) == 8).all() and (gr.sum(axis=0) == 6).all()
    assert not np.any(mf > 1) and not np.any(gr > 1)
    # Validate two-hop source membership independently by set union at each PC.
    for pc in range(d.shape[1]):
        hops = [set(np.flatnonzero(mf[:, g]).tolist()) for g in np.flatnonzero(gr[:, pc])]
        assert set.union(*hops) == set(np.flatnonzero(via[:, pc]).tolist())
    masks = {"Granule": via}
    for cell in ("Basket", "Stellate"):
        masks[cell] = mf @ graph["Granule_to_"+cell] @ graph[cell+"_to_PC"]
    result = {}
    by_pc = {"PC_local_id": range(d.shape[1]), "direct_n_MF": d.sum(axis=0)}
    for name, mat in masks.items():
        route = mat > 0
        common = route & d
        result[name] = {
            "structural_walks_including_multiplicity": int(mat.sum()),
            "distinct_MF_PC_pairs": int(route.sum()),
            "both": int(common.sum()),
            "direct_only_relative_to_route": int((d & ~route).sum()),
            "route_only_relative_to_direct": int((route & ~d).sum()),
            "neither": int((~route & ~d).sum()),
            "PC_with_shared_MF": int(common.any(axis=0).sum()),
            "MF_reaching_same_PC_both_ways": int(common.any(axis=1).sum()),
            "MF_per_PC_min_max": extent(route.sum(axis=0)),
            "shared_MF_per_PC_min_max": extent(common.sum(axis=0)),
            "mean_shared_MF_per_PC": float(common.sum(axis=0).mean()),
            "expected_shared_pairs_if_direct_uniform_given_route": float((route.sum(axis=0)*d.sum(axis=0)/d.shape[0]).sum()),
            "fraction_direct_pairs_also_reachable": float(common.sum()/d.sum()),
            "fraction_route_pairs_also_direct": float(common.sum()/route.sum()),
            "pairs_reached_by_multiple_walks": int((mat > 1).sum()),
            "max_walks_per_pair": int(mat.max()),
            "walk_matrix_sha256_i4_mf_by_pc": sha(mat.astype("<i4").tobytes()),
        }
        by_pc[name+"_n_MF"] = route.sum(axis=0)
        by_pc[name+"_n_shared_MF"] = common.sum(axis=0)
    result["PC0_example"] = {
        "direct_MFs": np.flatnonzero(d[:, 0]).tolist(),
        "via_granule_MFs": np.flatnonzero(via[:, 0]).tolist(),
        "shared_MFs": np.flatnonzero(d[:, 0] & (via[:, 0] > 0)).tolist(),
        "PC0_granule_afferents": np.flatnonzero(gr[:, 0]).tolist(),
        "MFs_per_granule": {str(g):np.flatnonzero(mf[:,g]).tolist() for g in np.flatnonzero(gr[:, 0])}}
    result["Granule_targets"] = {
        "projecting_to_any_PC": int(gr.any(axis=1).sum()),
        "projecting_to_no_PC": int((~gr.any(axis=1)).sum()),
        "projecting_to_no_PC_Basket_Stellate": int((~(gr.any(axis=1) |
            graph["Granule_to_Basket"].any(axis=1) | graph["Granule_to_Stellate"].any(axis=1))).sum())}
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(by_pc.keys())
    writer.writerows(zip(*by_pc.values()))
    return result, out.getvalue()


def passive(par):
    result = {}
    for name in list(par["populations"])[:6]:
        p = dict(zip(par["membrane_columns"], par["populations"][name]))
        limits = [p["bias_pA"]*(1+s*par["bias_relative_spread"]) for s in (-1, 1)]
        result[name] = {
            "bias_pA_without_extra_current": [round(x, 8) for x in limits],
            "passive_rheobase_pA": round(p["gL_nS"]*(p["Vth_mV"]-p["EL_mV"]), 8),
            "passive_equilibrium_mV": [round(p["EL_mV"]+i/p["gL_nS"], 8) for i in limits],
            "Vth_mV": p["Vth_mV"],
            "declared_oscillator_gain_pA": p["oscillator_gain_pA"],
            "oscillator_applied": name == "MF_L",
            "incoming": [k for section in ("scaffold_paths","new_paths") for k, v in par[section].items()
                         if v[1] == name],
            "outgoing": [k for section in ("scaffold_paths","new_paths") for k, v in par[section].items()
                         if v[0] == name]}
    return result


def main():
    manifest = read(MOD + "manifest_v2.json")
    assert read("models/full_network/full_network_v2.json") == ("../../" + MOD + "manifest_v2.json").encode()
    cfg = json.loads(manifest)
    par_bytes = read(BACK + "neural_parameters.json")
    par = json.loads(par_bytes)
    assert sha(par_bytes) == cfg["default_parameters_sha256"]
    archive_bytes = read(BACK + "scaffold_edges.npz")
    assert sha(archive_bytes) == cfg["pair_archive_sha256"]
    export = literals(OLD[0] + "/tools/extract_scaffold.py")
    prov_bytes = read(OLD[0] + "/model/scaffold_provenance.json")
    prov = json.loads(prov_bytes)
    assert prov["source"] == cfg["core_scaffold_source"] == export["FROZEN"] == WORKER
    assert prov["source_sha256"] == cfg["core_scaffold_sha256"] == export["SOURCE_SHA256"]
    assert export["ALIASES"] == {v["bsb_path"]: k for k, v in prov["paths"].items()}
    historical = {}
    for path in OLD:
        assert read(path + "/model/scaffold_edges.npz") == archive_bytes
        assert read(path + "/model/scaffold_provenance.json") == prov_bytes
        doc = read(path + "/docs/neural.md").decode().splitlines()
        statement = "MF→PC 是颗粒层的等效输入"
        assert statement in doc[8]
        old = json.loads(read(path + "/model/neural_parameters.json"))
        read(path+"/model/neural.py")
        read(path+"/model/neural_kernel.c")
        assert old["scaffold_paths"][DIRECT] == par["scaffold_paths"][DIRECT]
        historical[path] = {"line": 9, "statement": statement, "same_archive_bytes": True,
                            "n_old_populations": len(old["populations"]),
                            "extra_populations_in_rebuild": sorted(set(par["populations"])-set(old["populations"])),
                            "extra_core_in_rebuild": sorted(set(par["scaffold_paths"])-set(old["scaffold_paths"])),
                            "extra_synthetic_in_rebuild": sorted(set(par["new_paths"])-set(old["new_paths"]))}
    revisions = {}
    for rev in ("df1c9d9d45baaf0b5c6e5467302e50f0ef946791", "4400922c6f7a497b36943f8daa556b1391dc9c68",
                "97a6f3d1a066acdc7713f0d11b51bf7ac1139a47", REV):
        q = json.loads(read(BACK+"neural_parameters.json", rev))
        assert q["scaffold_paths"][DIRECT] == par["scaffold_paths"][DIRECT]
        revisions[rev] = {"populations": len(q["populations"]), "core": len(q["scaffold_paths"]),
                          "synthetic": len(q["new_paths"]), "direct_unchanged": True,
                          "missing_vs_baseline": sorted(set(par["new_paths"])-set(q["new_paths"]))}
    yaml_paths = ["legacy_runtime/dentate_nucleus_20260107.yaml", "legacy_runtime/dentate_nucleus_20260108SCA.yaml",
                  "models/mainline/normal.yaml", "models/mainline/normal_v2.yaml", "models/mainline/sca.yaml"]
    assert read(yaml_paths[0]) == read(yaml_paths[2]) and read(yaml_paths[1]) == read(yaml_paths[4])
    opts = [yaml_extract(p) for p in yaml_paths]
    assert all(p == opts[0] for p in opts)
    assert json.loads(read("models/mainline/normal_v2_parameters.json"))["params"]["w__"+DIRECT] == opts[0]["weight"]
    for path in ["scripts/generate_normal_v2_config.py", "model_registry.yaml", "docs/FINAL_FULL_NETWORK_REBUILD_SPEC.md",
                 "models/full_network/full_network_v1.json", "docs/current_model_architecture.md",
                 MOD+"source_ports.py",MOD+"contract.py",MOD+"spec.py",MOD+"runner.py",MOD+"route_controls.py",BACK+"neural_kernel.c",
                 *["legacy_runtime/cerebellar_models/connectome/"+name+".py"
                   for name in ("to_glomerulus","glomerulus_granule","glomerulus_golgi","golgi_glomerulus")]]:
        read(path)
    with np.load(io.BytesIO(archive_bytes), allow_pickle=False) as archive:
        assert set(archive.files) == set(prov["paths"])
        worker_cfg, worker_check = hdf_addresses(read(WORKER), archive, prov)
        registry_cfg, registry_check = hdf_addresses(read(REGISTRY), archive, prov)
        assert worker_check["sha256"] == prov["source_sha256"]
        diff = differences(worker_cfg, registry_cfg)
        assert diff == ["/components/0/module", "/storage/root"]
        syn = worker_cfg["simulations"]["nest_basal_activity"]["connection_models"][DIRECT]["synapses"][0].copy()
        assert syn.pop("model") == "tsodyks2_synapse" and syn == opts[0]
        assert worker_cfg["connectivity"][DIRECT]["indegree"] == 35
        assert par["scaffold_paths"][DIRECT] == ["MF_L", "PC_L", "mf_pc", "EX", syn["delay"], syn["weight"],
                                                  syn["U"], syn["tau_rec"], syn["tau_fac"], syn["x"]]
        graph, graph_info = static_graph(cfg, par, archive)
        shared, csv_text = overlap(graph)
    result = {
        "commit": REV, "method": "static topology and passive bounds only; no model imports or simulation",
        "biological_validation": False, "direct_mf_pc_pair_sha256": prov["paths"]["mf_pc"]["sha256_pair_array"],
        "source_sha256_by_commit_path": dict(sorted(sources.items())),
        "direct_legacy_yaml_files": yaml_paths, "direct_common_synapse": {"model": "tsodyks2_synapse", **syn},
        "same_legacy_hdf_direct_synapse": True, "historical": historical, "revisions": revisions,
        "worker_hdf": worker_check, "registry_hdf": registry_check, "embedded_json_diff_keys": diff,
        "structural_graph": graph_info, "structural_overlap": shared, "passive_bounds": passive(par),
        "pc_csv_sha256": sha(csv_text.encode())}
    for name, text in [("mf_origin_evidence.json", json.dumps(result, indent=2, ensure_ascii=False,
                         allow_nan=False)+"\n"), ("shared_mf_by_pc.csv", csv_text)]:
        path = OUT / name
        if CHECK:
            assert path.read_bytes() == text.encode(), name
        else:
            if path.exists():
                assert path.read_bytes() == text.encode(), "existing file differs: " + name
            else:
                with path.open("xb") as stream:
                    stream.write(text.encode())
    print("Verified" if CHECK else "Generated", REV, "graph", graph_info["topology_sha256"])
    print("Python",sys.version.split()[0],"NumPy", np.__version__, "h5py", h5py.__version__)
    print("Shared MF/PC pairs via Granule", shared["Granule"]["both"], "example", shared["PC0_example"])


if __name__ == "__main__":
    main()
