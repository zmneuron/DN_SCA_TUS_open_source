#!/usr/bin/env python3
"""Run an isolated, literature-informed Golgi upstream candidate.

This script never edits the canonical package. It copies the package into a
cycle-17 receipt directory, adds candidate MF/Granule->Golgi pathways there,
recomputes the candidate graph hashes, runs H_sham and neutral D_sham, and
writes an audit receipt. Counts are explicitly labelled engineering-scaled
candidates because the cited papers do not provide current mouse/age/region
specific reduced-network addresses.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, sys, textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANON_SRC = ROOT / "src" / "dn_sca_tus"
DEFAULT_OUT = ROOT / "research" / "full_network_rebuild_20261219" / "cycle_17" / "golgi_upstream_candidate_01"
PYTHON = Path("/root/.cache/dn-sca-tus-arm64/bin/python3.10")

# Literature-informed synaptic sign, weight and delay from Geminiani et al. 2019,
# Table 3, DOI 10.3389/fncom.2019.00035. Counts are deliberately engineering
# scaling choices, not direct mouse measurements.
CANDIDATES = [
    dict(name="MF_Golgi_lit_candidate", backend_name="MF_to_Golgi_lit_candidate",
         source="MF_L", target="Golgi_L", count=50, edge_count=2500,
         delay_ms=4.0, peak_nS=2.0, evidence_tier="literature",
         rationale="Glom-GoC weight/delay from Geminiani Table 3; 50 target indegree is a scaled candidate."),
    dict(name="Granule_Golgi_aa_lit_candidate", backend_name="Granule_to_Golgi_aa_lit_candidate",
         source="Granule_L", target="Golgi_L", count=18, edge_count=900,
         delay_ms=2.0, peak_nS=20.0, evidence_tier="literature",
         rationale="aa-GoC excitatory route and weight/delay from Geminiani Table 3; count is a reduced-network sensitivity candidate."),
    dict(name="Granule_Golgi_pf_lit_candidate", backend_name="Granule_to_Golgi_pf_lit_candidate",
         source="Granule_L", target="Golgi_L", count=74, edge_count=3700,
         delay_ms=5.0, peak_nS=0.4, evidence_tier="literature",
         rationale="pf-GoC excitatory route and weight/delay from Geminiani Table 3; count is a reduced-network sensitivity candidate."),
]

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def make_candidate(out: Path) -> tuple[Path, dict]:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    cand_src = out / "candidate_src" / "dn_sca_tus"
    shutil.copytree(CANON_SRC, cand_src)
    manifest_path = cand_src / "full_network" / "manifest_v2.json"
    params_path = cand_src / "full_network" / "backend" / "neural_parameters.json"
    manifest = json.loads(manifest_path.read_text())
    params = json.loads(params_path.read_text())
    for item in CANDIDATES:
        params["new_paths"][item["backend_name"]] = [
            item["source"], item["target"], item["count"], "EX",
            item["delay_ms"], item["peak_nS"], "all"
        ]
        manifest["pathways"].append({
            "name": item["name"], "source": item["source"], "target": item["target"],
            "sign": "excitatory", "rule": "fixed_indegree", "edge_count": item["edge_count"],
            "delay_ms": item["delay_ms"], "evidence_tier": item["evidence_tier"],
            "source_status": "engineering_closed_loop", "backend_name": item["backend_name"],
            "port": "EX", "mask": "all", "indegree": item["count"],
            "peak_nS": item["peak_nS"]
        })
    manifest["dynamic_backend_pathways"] = len(manifest["pathways"])
    manifest["dynamic_backend_edges"] = sum(int(p["edge_count"]) for p in manifest["pathways"])
    # Keep biological/scaffold counts and all canonical core hashes unchanged.
    params_path.write_text(json.dumps(params, indent=2, ensure_ascii=False) + "\n")
    manifest["default_parameters_sha256"] = sha(params_path)
    # Graph hash is computed after import from the candidate package.
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    return cand_src, manifest

def run_candidate(cand_src: Path, out: Path, manifest: dict) -> dict:
    runner = textwrap.dedent(r'''
        import json, sys
        from pathlib import Path
        from hashlib import sha256
        from dataclasses import asdict
        from dn_sca_tus.full_network.spec import build_default_manifest
        from dn_sca_tus.full_network.backend import NeuralCircuit
        from dn_sca_tus.full_network.contract import graph_hash
        from dn_sca_tus.full_network.runner import FullNetworkRunner
        from dn_sca_tus.full_network.conditions import make_condition_run
        root=Path(sys.argv[1])
        manifest_path=Path(__file__).resolve().parent/'dn_sca_tus'/'full_network'/'manifest_v2.json'
        manifest=json.loads(manifest_path.read_text())
        net=NeuralCircuit(seed=23, structure_seed=manifest['seed'], mode='MP', dt_ms=manifest['dt_ms'], exchange_ms=0.5)
        gh=graph_hash(net)
        net.close()
        manifest['default_graph_sha256']=gh
        manifest_path.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
        m=build_default_manifest()
        r=FullNetworkRunner(m,seed=23,mode='MP',dt_ms=0.1,exchange_ms=0.5,strict=True)
        rows=[]
        for condition in ('H_sham','D_sham'):
            rec=r.run(condition,duration_ms=200.0)
            rows.append(asdict(rec))
        out={'schema':'cycle17-golgi-upstream-candidate/1','candidate_manifest_sha256':sha256(manifest_path.read_bytes()).hexdigest(),
             'candidate_graph_sha256':gh,'rows':rows,
             'boundaries':{'real_samples':0,'animal_count':0,'biological_validation':False,
                'disease_profile':'SCA_unspecified','candidate_status':'isolated_engineering_candidate'}}
        (root/'receipt.json').write_text(json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    ''')
    runner_path = out / "candidate_src" / "run_candidate.py"
    runner_path.write_text(runner)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(cand_src.parent)
    env["HDF5_USE_FILE_LOCKING"] = "FALSE"
    p = subprocess.run([str(PYTHON), str(runner_path), str(out)], env=env,
                       cwd=str(out), text=True, capture_output=True)
    (out/"run.stdout.log").write_text(p.stdout)
    (out/"run.stderr.log").write_text(p.stderr)
    if p.returncode:
        raise RuntimeError(f"candidate failed exit={p.returncode}: {p.stderr[-2000:]}")
    return json.loads((out/"receipt.json").read_text())

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--output',type=Path,default=DEFAULT_OUT); args=ap.parse_args()
    out=args.output.resolve()
    cand_src, manifest = make_candidate(out)
    receipt = run_candidate(cand_src,out,manifest)
    rows=[]
    for r in receipt['rows']:
        rows.append({
            'condition':r['condition'],'spike_count':r['n_spikes'],
            'Golgi_L':r['population_spike_counts'].get('Golgi_L'),
            'Granule_L':r['population_spike_counts'].get('Granule_L'),
            'PC_L':r['population_spike_counts'].get('PC_L'),
            'Lat_E_L':r['population_spike_counts'].get('Lat_E_L'),
            'disease_status':r['disease_status'],'evidence_label':r['evidence_label']})
    report = '# Golgi 上游隔离候选审查\n\n'
    report += f'''本目录复制 canonical `src/dn_sca_tus` 后，仅在候选副本加入三条上游兴奋性路径。canonical manifest、runner、参数和历史结果未改动。\n\n## 文献约束\n\n- Geminiani et al. 2019, DOI [10.3389/fncom.2019.00035](https://doi.org/10.3389/fncom.2019.00035), Table 3 reports Glom→GoC 2.0 nS, 4.0 ms, aa→GoC 20 nS, 2.0 ms and pf→GoC 0.4 nS, 5.0 ms.\n- Solinas et al. review table reproduced in Casali et al. 2016, DOI [10.3389/fncel.2016.00176](https://doi.org/10.3389/fncel.2016.00176), Table 1 reports Glomeruli→GoC convergence 50:1 and divergence 1:3.6, while granule routes are separated into aa and pf classes.\n- These values are rat/mouse scaffold or review-level priors, not eight-month mouse lateral-nucleus slice measurements. Path counts 50, 18 and 74 per Golgi are reduced-network engineering candidates and are not admitted biological parameters.\n\n## Candidate paths\n\n| path | indegree per Golgi | weight | delay | status |\n|---|---:|---:|---:|---|\n'''
    for c in CANDIDATES:
        report += f"| {c['name']} | {c['count']} | {c['peak_nS']} nS | {c['delay_ms']} ms | isolated candidate, {c['rationale']} |\n"
    report += "\n## 200 ms seed=23 readout\n\n"
    report += "| condition | Golgi spikes | Granule spikes | PC spikes | Lat_E spikes | disease status |\n|---|---:|---:|---:|---:|---|\n"
    for row in rows:
        report += f"| {row['condition']} | {row['Golgi_L']} | {row['Granule_L']} | {row['PC_L']} | {row['Lat_E_L']} | {row['disease_status']} |\n"
    report += '''\nThe candidate makes Golgi dynamically active under the synthetic network drive. This is an engineering result, not a validation of cerebellar physiology. H and neutral D are expected to be identical because `SCA_unspecified` remains unparameterized. The candidate does not identify MF versus aa/pf contributions from data and must not be promoted to the canonical scaffold without same-age, same-region induced EPSC and animal-level holdout data.\n\n## Decision\n\n`Golgi cortical loop: Revise, candidate-only`. `canonical manifest: unchanged`. `SCA profile: not activated`. `TUS transfer: synthetic only`.\n\n## Rejection conditions\n\nReject or revert if the added paths cannot be source-identified, if Golgi firing requires arbitrary DC drive, if held-out EPSC/F-I data are not matched, or if changing counts changes conclusions without independent constraints.\n'''
    (out/'REPORT_zh.md').write_text(report)
    # concise metadata and hashes
    files = sorted(p for p in out.rglob('*') if p.is_file() and p.name not in {'sha256.json'})
    hashes={str(p.relative_to(out)):sha(p) for p in files}
    (out/'sha256.json').write_text(json.dumps({'schema':'cycle17-sha256/1','files':hashes},indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({'output':str(out),'rows':rows,'candidate_manifest':str(out/'candidate_src/dn_sca_tus/full_network/manifest_v2.json')},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
