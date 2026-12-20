"""Validate the executable graph, its C buffers and the registered pair archive."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Mapping

import numpy as np

from .backend import NeuralCircuit, PORTS
from .cell_contract import verify_cells, verify_initial
from .spec import FullNetworkManifest, build_default_manifest, read_contract

BACKEND = Path(__file__).resolve().parent / "backend"


def _check(ok, message):
    if not ok:
        raise ValueError(f"network contract: {message}")


def graph_hash(net: NeuralCircuit) -> str:
    """Topology only. Physical delays are validated separately for each dt."""
    return sha256(net.edges[:, [0, 1, 2, 4]].astype("<i4").tobytes()).hexdigest()


def _check_mask(net, spec, pre, post, target, candidate):
    expected = np.full(len(target), spec.indegree, dtype=int)
    if spec.mask == "left_flex":
        expected[(net._ip[target, 1] != 0) | ~np.isin(net._ip[target, 2], (0, 2))] = 0
    counts = np.bincount(post - target[0], minlength=len(target))
    _check(np.array_equal(counts, expected), f"{spec.name} per-target indegree")
    _check(np.all(pre != post), f"{spec.name} engineered self-contact")
    # Edges for one path are lexicographically ordered by source, target.
    dup = (np.diff(pre) == 0) & (np.diff(post) == 0)
    _check(not np.any(dup), f"{spec.name} repeated pair")
    if spec.mask == "candidate_projection":
        _check(np.all(candidate[pre]), f"{spec.name} projection mask")
    if spec.mask == "LF":
        _check(np.all(net._ip[pre, 1] == 0), f"{spec.name} forelimb mask")
    if spec.mask in {"homonymous", "limb"}:
        end = 3 if spec.mask == "homonymous" else 2
        _check(np.array_equal(net._ip[pre, 1:end], net._ip[post, 1:end]), f"{spec.name} pool mask")


def validate_manifest(manifest: FullNetworkManifest):
    manifest.validate()
    registered = build_default_manifest()
    for key in ("model_id", "version", "seed", "populations", "pathways", "tus_routes"):
        _check(getattr(manifest, key) == getattr(registered, key), f"unregistered {key}")
    defaults = {v.name: v.tus_route for v in registered.conditions}
    _check(all(v.tus_route == defaults[v.name] for v in manifest.conditions), "condition route mapping")


def verify_backend(manifest: FullNetworkManifest, net: NeuralCircuit,
                   overrides: Mapping[str, float], *, intrinsic_overrides=None) -> dict:
    """Fail before the first tick, including when counts balance across corrupt paths."""
    validate_manifest(manifest)
    cfg = read_contract()
    _check(net.structure_seed == manifest.seed, "structural seed changed")
    for name, field in (("neural_parameters.json","default_parameters_sha256"),
                        ("scaffold_edges.npz","pair_archive_sha256")):
        _check(sha256((BACKEND / name).read_bytes()).hexdigest() == cfg[field], name)
    par = json.loads((BACKEND / "neural_parameters.json").read_text())
    _check(tuple(manifest.population_counts) == net.population_names, "population order")
    _check(len(net.cells) == manifest.total_cells, "population total")
    _check(net._ip.shape == (manifest.total_cells, 4) and net._fp.shape == (manifest.total_cells, 13)
           and np.isfinite(net._fp).all(), "native cell parameters")
    fields = verify_cells(manifest, net, par, intrinsic_overrides or {})
    start = 0
    for kind, p in enumerate(manifest.populations):
        gids = net.population_gids(p.name)
        _check(np.array_equal(gids, np.arange(start, start+p.count)), f"{p.name} gid block")
        _check(np.all(net._ip[gids, 0] == kind) and np.array_equal(net._ip[gids, 3], np.arange(p.count)),
               f"{p.name} native identities")
        _check(all((cell["gid"],cell["population"],cell["local_id"]) == (start+i,p.name,i)
                   for i,cell in enumerate(net.cells[start:start+p.count])), f"{p.name} exported identities")
        equation = ("phase_encoder" if p.name in {"Ia","Skin"} else
                    "conductance_escape_IO" if p.name == "IO_L" else "conductance_LIF")
        _check(p.equation == equation, f"{p.name} equation")
        start += p.count
    candidate = np.asarray([c["candidate_Lat_to_VL"] for c in net.cells], dtype=np.uint8)
    _check(sha256(candidate.tobytes()).hexdigest() == cfg["projection_mask_sha256"], "projection identities")
    _check(len(net.pathways) == len(manifest.pathways), "path count")
    _check(set(overrides) <= {p.backend_name for p in manifest.pathways}, "unknown override")
    edges = net.edges
    _check(edges.shape == (sum(p.edge_count for p in manifest.pathways), 5), "edge count")
    _check(np.array_equal(net._edge4,edges[:,1:]), "C target/path/delay/receptor buffer")
    _check(np.all((edges[:,:2] >= 0) & (edges[:,:2] < manifest.total_cells)), "edge bounds")
    _check(np.all(np.diff(edges[:,0]) >= 0), "source sort")
    expected_offsets = np.r_[0,np.cumsum(np.bincount(edges[:,0],minlength=len(net.cells)))]
    _check(np.array_equal(net._offset,expected_offsets), "C source offsets")
    _check(net._paths.shape == (len(manifest.pathways),5), "native weight table")
    grouped = edges[np.argsort(edges[:,2],kind="stable")]
    i = 0
    with np.load(BACKEND / "scaffold_edges.npz", allow_pickle=False) as archive:
        _check(set(archive.files) == {p.pair_key for p in manifest.pathways if p.pair_key}, "pair keys")
        for pid, (spec,row) in enumerate(zip(manifest.pathways, net.pathways)):
            core = spec.pair_key is not None
            weight = overrides.get(spec.backend_name,spec.peak_nS)
            release = par["scaffold_paths"][spec.backend_name][6:] if core else [0,0,0,1]
            expected = dict(path_id=pid, name=spec.backend_name, source=spec.source, target=spec.target,
                            source_type="registered_BSB_scaffold" if core else "synthetic_fixed_indegree",
                            receptor=spec.port, delay_ms=spec.delay_ms, n_edges=spec.edge_count,
                            peak_nS=weight, U=release[0], tau_rec_ms=release[1], tau_fac_ms=release[2],
                            initial_x=release[3], initial_u=.5 if release[1] else 0)
            _check(row == expected, f"{spec.name} path parameters")
            _check(np.array_equal(net._paths[pid],[weight,*release]), f"{spec.name} C release parameters")
            block = grouped[i:i+spec.edge_count]
            i += spec.edge_count
            pre,post = block[:,:2].T
            source = net.population_gids(spec.source)
            target = net.population_gids(spec.target)
            _check(np.all((block[:,2] == pid) & (block[:,4] == PORTS.index(spec.port)))
                   and np.allclose(block[:,3]*net.dt_ms, spec.delay_ms, atol=1e-10,rtol=0),
                   f"{spec.name} path index/port/delay")
            _check(source[0] <= pre.min() and pre.max() <= source[-1] and target[0] <= post.min()
                   and post.max() <= target[-1], f"{spec.name} source/target bounds")
            if core:
                pairs = archive[spec.pair_key]
                _check(sha256(pairs.astype("<i4").tobytes()).hexdigest() == spec.pair_sha256,
                       f"{spec.name} raw pair order")
                sorted_pairs = pairs[np.lexsort((pairs[:,1],pairs[:,0]))]
                _check(np.array_equal(sorted_pairs, block[:,:2]-[source[0],target[0]]),
                       f"{spec.name} registered addresses")
            else:
                _check_mask(net, spec, pre, post, target, candidate)
    topology = graph_hash(net)
    _check(topology == cfg["default_graph_sha256"], "frozen address hash")
    fields.update(verify_initial(manifest,net,par))
    return {**fields,"topology_sha256": topology,"manifest_scaffold_sha256":manifest.scaffold_sha256,
            "rate_filter_initial_Hz":par["rate_filter_initial_Hz"], "slow_rate_tau_ms":par["slow_rate_tau_ms"],
            "structure_seed":net.structure_seed, "registered_pairs":manifest.registered_core_edges,
            "engineered_pairs":len(net.edges)-manifest.registered_core_edges,
            "effective_synapses_sha256":sha256(net._paths.astype("<f8").tobytes()).hexdigest(),
            "effective_cells_sha256":sha256(net._fp.astype("<f8").tobytes()).hexdigest(),
            "verified":True}
