"""Reconstruct every BSB soma pair from inc and out without importing the BSB reader."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

import h5py
import numpy as np

from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.contract import BACKEND, verify_backend
from dn_sca_tus.full_network.spec import build_default_manifest, read_contract

ROOT = Path(__file__).resolve().parents[2]
PROVENANCE = ROOT/"healthy_mouse_closed_loop_precise/model/scaffold_provenance.json"
NAMES = {"io":"IO_L","purkinje_cell":"PC_L","dn_excitatory_glutamatergic":"Lat_E_L",
         "dn_inhibitory_local":"Lat_I_local_L","dn_inhibitory_nucleo_olivary":"Lat_I_NO_L",
         "mossy_fibers":"MF_L"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def ordered(pairs):
    return np.asarray(pairs[np.lexsort((pairs[:,1],pairs[:,0]))], dtype="<i4")


def placements(group):
    sizes = {name:len(chunk["position"]) for name,chunk in group.items()}
    require(sizes == json.loads(group.attrs["chunks"]), "placement sizes")
    offsets = {}
    start = 0
    for key in sorted(sizes, key=int):
        offsets[key] = (start, sizes[key])
        start += sizes[key]
    require(start == group.attrs["len"],"placement total")
    return offsets


def restore(path, direction, layout):
    local = "pre" if direction == "out" else "post"
    global_ = "post" if local == "pre" else "pre"
    chunks = []
    for chunk_name, chunk in path[direction].items():
        lo, nlocal = layout[path.attrs[local]][chunk_name]
        local_ids = chunk["local_locs"][:,0]
        remote_ids = chunk["global_locs"][:,0]
        require(local_ids.shape == remote_ids.shape and np.all((0<=local_ids) & (local_ids<nlocal)),
                f"invalid local addresses {path.name} {direction}")
        slices = sorted((int(offset), name) for name,offset in chunk.attrs.items() if name.isdecimal())
        require(slices and slices[0][0]==0 and len(slices)==len(chunk.attrs["chunk_list"]), "chunk spans")
        for (i, key), (end, _) in zip(slices, slices[1:]+[(len(local_ids),None)]):
            shift, nremote = layout[path.attrs[global_]][key]
            require(i < end and end<=len(local_ids) and
                    np.all((remote_ids[i:end]>=0)&(remote_ids[i:end]<nremote)), "invalid remote addresses")
            pair = np.column_stack((local_ids[i:end]+lo,remote_ids[i:end]+shift))
            chunks.append(pair if local=="pre" else pair[:,::-1])
    return ordered(np.concatenate(chunks))


def audit(path):
    cfg=read_contract()
    manifest=build_default_manifest()
    provenance=json.loads(PROVENANCE.read_text())
    require(provenance["source"]==cfg["core_scaffold_source"] and
            provenance["source_sha256"]==cfg["core_scaffold_sha256"]==sha256(path.read_bytes()).hexdigest(),
            "raw HDF5 provenance")
    net = NeuralCircuit(seed=manifest.seed)
    try:
        report=verify_backend(manifest,net,{})
        rows=[]
        with h5py.File(path,"r") as h, np.load(BACKEND/"scaffold_edges.npz",allow_pickle=False) as archive:
            layout = {key:placements(group) for key,group in h["placement"].items()}
            require(set(layout)==set(NAMES), "population names")
            for key,name in NAMES.items():
                require(manifest.population_counts[name]==sum(n for _,n in layout[key].values()),
                        f"population size {name}")
            require(set(h["connectivity"])=={p["bsb_path"] for p in provenance["paths"].values()},
                    "unaccounted BSB paths")
            for pid,spec in enumerate(manifest.pathways):
                if not spec.pair_key:
                    continue
                registered=provenance["paths"][spec.pair_key]
                g=h["connectivity"][registered["bsb_path"]]
                require((spec.source,spec.target)==(NAMES[g.attrs["pre"]],NAMES[g.attrs["post"]]), "identity")
                inc,out = (restore(g,d,layout) for d in ("inc","out"))
                native = net.edges[net.edges[:,2]==pid,:2]
                realized = ordered(native-[net.population_gids(pop)[0] for pop in (spec.source,spec.target)])
                raw = archive[spec.pair_key]
                checks=dict(inc_out=np.array_equal(inc,out),inc_npz=np.array_equal(inc,ordered(raw)),
                            out_native=np.array_equal(out,realized),
                            sizes=len(inc)==g.attrs["len"]==registered["n"]==spec.edge_count,
                            unique=len(np.unique(inc,axis=0))==registered["unique_pairs"],
                            order_hash=sha256(raw.tobytes()).hexdigest()==registered["sha256_pair_array"])
                rows.append(dict(path=spec.name,source_path=g.name,registered_pairs=len(inc),
                                 self_contacts=int(np.count_nonzero(native[:,0]==native[:,1])),
                                 peak_nS=spec.peak_nS,sorted_pair_sha256=sha256(inc.tobytes()).hexdigest(),
                                 checks={k:bool(v) for k,v in checks.items()},passed=bool(all(checks.values()))))
        no_incoming=[pop for pop in net.population_names if not any(
            p["target"]==pop and p["peak_nS"] for p in net.pathways)]
        return dict(schema="independent-bsb-addresses/2",evidence_label="engineering",
                    biological_validation=False,source_sha256=cfg["core_scaffold_sha256"],
                    script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                    provenance_sha256=sha256(PROVENANCE.read_bytes()).hexdigest(),layout=layout,
                    verified_backend=report,paths=rows,no_nonzero_incoming_path=no_incoming,
                    self_contacts=sum(r["self_contacts"] for r in rows),
                    zero_weight_registered_pairs=sum(r["registered_pairs"] for r in rows if r["peak_nS"]==0),
                    passed=len(rows)==20 and sum(r["registered_pairs"] for r in rows)==46540
                    and all(r["passed"] for r in rows))
    finally:
        net.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,default=ROOT/read_contract()["core_scaffold_source"])
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    report=audit(args.input)
    with args.output.open("x") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    print("paths",len(report["paths"]), "self_contacts",report["self_contacts"],
          "zero_weight_pairs",report["zero_weight_registered_pairs"],"passed",report["passed"])
    return int(not report["passed"])


if __name__=="__main__":
    raise SystemExit(main())
