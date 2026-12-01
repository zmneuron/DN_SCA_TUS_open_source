"""Export exact BSB pre/post soma indices for the reduced solver (requires parent ARM64 stack)."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import shutil
import tempfile

import numpy as np

FROZEN = "research/modeling_revision_execution_v1/full_network_smoke/20261011T084316Z-mainline-normal_v2_candidate/data/input_scaffold.hdf5"
SOURCE_SHA256 = "b9cfc48f162dc77de9f32ae1e5981cfa7d5655a828ed407c8cba60e84d74201c"
ALIASES = {
    "mossy_fibers_to_purkinje": "mf_pc",
    "mossy_fibers_to_dn_excitatory_glutamatergic": "mf_lat_fast",
    "mossy_fibers_to_dn_excitatory_glutamatergic_slow": "mf_lat_slow",
    "purkinje_to_dn_excitatory_glutamatergic": "pc_lat",
    "dn_excitatory_to_inhibitory_local": "lat_local",
    "dn_inhibitory_local_to_excitatory": "local_lat",
    "io_to_purkinje": "io_pc",
    "dn_inhibitory_nucleo_olivary_to_io": "noli_io",
    "purkinje_to_dn_inhibitory_nucleo_olivary": "pc_noli",
    "dn_excitatory_to_inhibitory_nucleo_olivary": "lat_noli",
    "dn_inhibitory_local_to_local": "local_local",
    "dn_inhibitory_local_to_nucleo_olivary": "local_noli",
    "dn_rim_excitatory_to_excitatory": "lat_lat",
    "io_to_dn_excitatory_glutamatergic": "io_lat",
    "io_to_dn_inhibitory_local": "io_local",
    "io_to_dn_inhibitory_nucleo_olivary": "io_noli",
    "io_to_io": "io_io",
    "mossy_fibers_to_dn_inhibitory_local": "mf_local",
    "mossy_fibers_to_dn_inhibitory_nucleo_olivary": "mf_noli",
    "purkinje_to_dn_inhibitory_local": "pc_local",
}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("parent_project", type=Path)
    p.add_argument("output_directory", type=Path)
    a = p.parse_args()
    parent = a.parent_project.resolve()
    path = parent / FROZEN
    if sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected frozen worker input SHA256 differing from its registry scaffold")
    sys.path[:0] = [str(parent / "legacy_runtime"), str(parent / "src")]
    from dn_sca_tus.runtime_compat import apply_runtime_compatibility
    apply_runtime_compatibility()
    from bsb import from_storage
    scratch = tempfile.TemporaryDirectory(prefix="cloop-scaffold-")
    disposable = Path(scratch.name) / "worker_copy.hdf5"
    shutil.copyfile(path, disposable)  # BSB may rewrite embedded configuration on open.
    s = from_storage(str(disposable))
    graph = {}
    info = {}
    for name, key in ALIASES.items():
        conn = s.get_connectivity_set(name)
        src, dst = conn.load_connections().all()  # BSB resolves chunk-local indices.
        graph[key] = pairs = np.column_stack((src[:, 0], dst[:, 0])).astype("<i4")
        info[key] = dict(bsb_path=name, n=len(pairs), unique_pairs=len(np.unique(pairs, axis=0)),
                         sha256_pair_array=sha256(pairs.tobytes()).hexdigest())
    if not (len(graph["pc_lat"]) == 11250 and np.all(np.bincount(graph["pc_lat"][:, 1])==50)):
        raise ValueError("PC-Lat indegree drift")
    fast, slow = [set(map(tuple, graph[k].tolist())) for k in ("mf_lat_fast","mf_lat_slow")]
    if (len(fast), len(slow), len(fast & slow)) != (1125,1125,51):
        raise ValueError("Fast/slow terminal addresses do not match registered scaffold")
    output = a.output_directory
    output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output/"scaffold_edges.npz", **graph)
    manifest = dict(source=FROZEN, source_sha256=SOURCE_SHA256, bsb="7.3.1", unit="pair of soma indices",
                    numbering="BSB local zero-based within each named cell population; column 0 presynaptic, 1 postsynaptic",
                    scope="Full scaffold addresses. The solver can select a subset. Addresses do not identify Lat-VL cells histologically.",
                    populations={k:len(s.get_placement_set(k)) for k in s.cell_types.keys()},
                    mf_fast_slow_common_pairs=len(fast&slow), paths=info)
    (output/"scaffold_provenance.json").write_text(json.dumps(manifest,indent=2)+"\n")

if __name__ == "__main__":
    main()
