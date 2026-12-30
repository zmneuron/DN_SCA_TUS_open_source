"""Challenge the public disease parameter inputs and replay the frozen short controls."""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (AcousticExposure, DiseaseProfile, FullNetworkRunner,
                                     build_default_manifest)
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save

PC = "purkinje_to_dn_excitatory_glutamatergic"
IO = "olivary_to_olivary_registered"
PROFILE = "SCA_unspecified"
GATE = RESEARCH / "cycle_04/protocol.md"


def probe():
    m = build_default_manifest()
    def run(*, name="fixture", paths=None, intrinsic=None, legacy=None, manifest=m):
        candidate = DiseaseProfile(name, {PC: 1.1} if paths is None else paths, "hypothesis", intrinsic)
        return FullNetworkRunner(manifest, disease_overrides=legacy,
                                 disease_profiles={PROFILE: candidate}).run("D_sham", duration_ms=1.)
    implicit = replace(m, conditions=tuple(
        replace(c, parameter_overrides={PC: 1.1}) if c.name.startswith("D") else c
        for c in m.conditions))
    faults = {
        "unverified_subtype": lambda: run(name="SCA3"),
        "unverified_subtype_embedded": lambda: run(name="prior_sca_1_bias"),
        "unverified_status": lambda: run(name="animal-confirmatory"),
        "empty_hypothesis": lambda: run(paths={}),
        "empty_nested_fields": lambda: run(paths={}, intrinsic={"Lat_E_L": {}}),
        "mixed_inputs": lambda: run(legacy={PC: 1.1}),
        "implicit_manifest": lambda: FullNetworkRunner(implicit).run("D_sham",duration_ms=1.),
        "inactive_io": lambda: run(paths={IO: .15}),
        "inactive_io_legacy": lambda: FullNetworkRunner(m, disease_overrides={IO:.15}).run("D_sham",duration_ms=1.),
        "expression_as_parameter": lambda: run(paths={"expression_ratio": 1.1}),
        "cv_as_parameter": lambda: run(intrinsic={"Lat_E_L": {"isi_cv": .25}}),
    }
    rows = {}
    for key, attempt in faults.items():
        try:
            got = attempt()
        except ValueError as exc:
            rows[key] = dict(pass_check=True, rejected=str(exc))
        else:
            rows[key] = dict(pass_check=False, unexpected=got.overrides, status=got.disease_status)
    path, param = {PC: 1.1}, {"Lat_E_L": {"bias_pA": 190.}}
    runner = FullNetworkRunner(m, disease_profiles={PROFILE: DiseaseProfile("fixture",path,"hypothesis",param)})
    path[PC] = 1.2
    param["Lat_E_L"]["bias_pA"] = 210.
    changed = runner.run("D_sham", duration_ms=1.)
    rows["mutable_fields"] = dict(pass_check=(changed.overrides["pathways"][PC]==1.1 and
                                 changed.overrides["intrinsic"]["Lat_E_L"]["bias_pA"]==190.),
                                 actual=changed.overrides)
    legacy = FullNetworkRunner(m, disease_overrides={PC:1.1}).run("D_sham",duration_ms=1.)
    rows["legacy_explicit"] = dict(pass_check=(legacy.overrides.get("source")=="legacy_pathway_hypothesis"
                                  and legacy.evidence_label=="hypothesis"),actual=legacy.overrides)
    return rows


def main(output, only_probe):
    folder = fresh(output)
    faults = probe()
    save(folder/"parameter_probes.json", faults)
    checks={k:v["pass_check"] for k,v in faults.items()}
    if not only_probe:
        m=build_default_manifest()
        hypothesis=DiseaseProfile("fixture",{PC:1.1},"hypothesis",{"Lat_E_L":{"bias_pA":190.}})
        events, receipts={},{}
        for tag, settings in (("neutral",{}),("hypothesis",{PROFILE:hypothesis})):
            runner=FullNetworkRunner(m,disease_profiles=settings,seed=20261219)
            for condition in ("H_sham","H_TUS","D_sham","D_TUS"):
                kwargs={} if condition.endswith("sham") else dict(
                    exposure=AcousticExposure("direct_lcn",500.,480.,1000.,.5,"Lat_E_L"),
                    tus_gain_nS_per_pa=1e-5,synthetic_opt_in=True)
                r,raw=runner.run_raw(condition,duration_ms=20.,**kwargs)
                key=f"{tag}_{condition}"
                events[key]=np.column_stack((np.rint(raw["spike_times"]/.1),raw["spike_ids"])).astype("<i4")
                receipts[key]=raw["receipt"]
                exp=("healthy_reference" if condition.startswith("H") else "unparameterized_neutral"
                     if tag=="neutral" else "profiled_hypothesis")
                checks[key+"_status"]=(r.disease_status==exp and not r.biological_validation and
                    r.animal_count==0 and r.behavior["incomplete"] and r.behavior["valid_steps"]==0)
        for suffix in ("sham","TUS"):
            ref="neutral_H_"+suffix
            for case in ("neutral_D_","hypothesis_H_"):
                test=case+suffix
                checks[test+"_identity"]=bool(np.array_equal(events[ref],events[test]) and
                                       receipts[ref]["graph"]==receipts[test]["graph"])
            diff=receipts["hypothesis_D_"+suffix]["graph"]
            checks[suffix+"_localized_override"]=all(diff[k]!=receipts[ref]["graph"][k] for k in
                            ("effective_cells_sha256","effective_synapses_sha256"))
        checks["one_topology"]=len({r["graph"]["topology_sha256"] for r in receipts.values()})==1
        save(folder/"runs.json",receipts)
        npz(folder/"events.npz",**events)
    failed=[k for k,v in checks.items() if not v]
    save(folder/"overview.json",dict(context(__file__,GATE),seed=20261219,checks=checks,failed=failed,
                                    engineering_checks=not failed))
    index(folder)
    print(len(checks),"checks, failures:",failed)
    return int(bool(failed))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--only-probe",action="store_true")
    raise SystemExit(main(**vars(parser.parse_args())))
