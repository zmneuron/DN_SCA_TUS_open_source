"""Save native replay arrays and audit them offline via exact decimal integrals."""
from decimal import Decimal
import argparse
import json
from hashlib import sha256
from pathlib import Path
import numpy as np
from scripts.research.network_artifacts import SOURCE, RESEARCH, context, fresh, hash_file, index, npz, save

D = RESEARCH / "cycle_07"
REFERENCE = D / "synaptic_peer"
TARGET = "Lat_E_L"
SEED = 20261219


def fixtures():
    for i, level in enumerate([100., 100.1, 100.01, 100.001]):
        yield f"constant{i}", np.full(5000, level), 0, 5005, "euler"
    yield "alternating", np.tile([-10000.1, 10000.1], 100), 0, 205, "euler"
    yield "pending", np.tile([-3600.123, 48.02, -300.015, -0.0, 123.5], 19), 5, 100, "exponential_midpoint"
    yield "zero", np.zeros(15), 1, 20, "euler"
    yield "offset", np.r_[np.full(28, -4000.031), np.full(7, 10.015)], 3, 40, "exponential_midpoint"


def generate(folder):
    from dn_sca_tus.full_network import (FullNetworkRunner, CurrentDrive, build_default_manifest,
                                         make_synthetic_waveform, replay_current)
    rows = {}
    for name, samples, onset, n, solver in fixtures():
        w = make_synthetic_waveform(samples, sample_interval_ms=.1, receptor="IPSC", holding_mV=0.)
        r = replay_current(w, dt_ms=.1, duration_ms=len(samples)/10)
        drive = CurrentDrive(r, TARGET, 0, onset_ms=onset/10)
        receipt, raw = FullNetworkRunner(build_default_manifest(), seed=SEED, membrane_solver=solver).run_raw(
            "D_sham", duration_ms=n/10, current_drive=drive)
        npz(folder/(name+".npz"), source=samples, received=raw["native_waveform_pA"],
            excluded=raw["waveform_refractory_mask"], times=raw["spike_times"], gids=raw["spike_ids"])
        rows[name] = raw["receipt"]
        print(name, receipt.waveform_drive["charge_balance_residual_pA_ms"], flush=True)
    save(folder/"receipt.json", dict(context(__file__, D/"protocol.md"), rows=rows,
                                     scope="synthetic commands only", seed=SEED))
    index(folder)


def decimal_charge(values):
    return float(sum((Decimal(str(float(v))) for v in values), Decimal(0)) / 10)


def verify(folder, source):
    files = json.loads((source/"sha256.json").read_text())
    if set(files) != {"receipt.json", *(k+".npz" for k,*_ in fixtures())} or any(
            hash_file(source/name) != data["sha256"] for name,data in files.items()):
        raise ValueError("changed delivery cache")
    receipts = json.loads((source/"receipt.json").read_text())
    pars = json.loads((SOURCE/"backend/neural_parameters.json").read_text())
    gid = sum(pars["populations"][p][0] for p in
              ["MF_L","Granule_L","Golgi_L","Basket_L","Stellate_L","PC_L"])
    refractory = Decimal(str(pars["populations"][TARGET][pars["membrane_columns"].index("refractory_ms")]))
    ttl = int(refractory * 10)
    previous = json.loads((REFERENCE/"arithmetic.json").read_text())
    prior = json.loads((REFERENCE/"prior.json").read_text())
    results = {}
    passed = True
    for name, samples, onset, n, solver in fixtures():
        with np.load(source/(name+".npz"),allow_pickle=False) as arrays:
            actual, mask, times, ids, saved = (arrays[k] for k in ["received","excluded","times","gids","source"])
        spikes = set(round(float(t)*10) for t in times[ids == gid])
        row = receipts["rows"][name]
        info = row["waveform_drive"]
        ticks = np.rint(times * 10).astype("<i4")
        raster = np.column_stack((ticks, ids)).astype("<i4")
        expected = np.array([-samples[i-onset-1] if onset < i <= onset+len(samples) else 0.
                             for i in range(n)], dtype="<f8")
        blocked = np.array([any(i-k in spikes for k in range(ttl)) for i in range(n)], dtype=np.uint8)
        included = (np.arange(n) > onset) & (np.arange(n) <= onset + len(samples))
        split = {}
        for idx, prefix in [(0,"applied"),(1,"refractory_excluded"),(None,"scheduled")]:
            subset = expected[included if idx is None else included & (blocked == idx)]
            split[prefix+"_ticks"] = len(subset)
            split[prefix+"_inward_pA_ms"] = decimal_charge(subset)
            split[prefix+"_absolute_pA_ms"] = decimal_charge(abs(subset))
        pending = samples[split["scheduled_ticks"]:]
        split["pending_ticks"] = len(pending)
        split["pending_outward_pA_ms"] = decimal_charge(pending)
        checks = {key:(abs(info[key]-value) <= 1e-9 if key.endswith("_pA_ms") else info[key]==value)
                  for key,value in split.items()}
        checks.update(address=gid==info["gid"], source=samples.tobytes()==saved.tobytes(),
            delivered=expected.tobytes()==actual.tobytes(), mask=blocked.tobytes()==mask.tobytes(),
            command_digest=sha256(expected).hexdigest()==info["command_sha256"]==info["native_waveform_sha256"],
            mask_digest=sha256(blocked).hexdigest()==info["refractory_mask_sha256"],
            clock=np.array_equal(ticks.astype(float)*.1,times), refractory=ttl==info["refractory_duration_ticks"],
            event_digest=sha256(raster).hexdigest()==row["spike_sha256"],
            solver=row["numerics"]["membrane_solver"]==solver,
            neutral=row["disease_status"]=="unparameterized_neutral",
            behavior=row["behavior"]["incomplete"] is True and row["behavior"]["valid_steps"]==0)
        if name == "alternating":
            checks["exclusion_exercised"] = split["refractory_excluded_absolute_pA_ms"] > 0
        history = {}
        if name.startswith("constant"):
            j = int(name[-1])
            history = dict(previous[j], old_run=prior["rounding"][j])
        passed &= all(checks.values())
        results[name] = dict(reference=split, checks=checks, target_spikes=len(spikes), history=history,
                             signed_residual=info["charge_balance_residual_pA_ms"],
                             absolute_residual=info["absolute_charge_residual_pA_ms"],
                             max_vs_decimal=max(abs(info[key]-value) for key,value in split.items()))
    count = sum(len(x["checks"]) for x in results.values())
    save(folder/"receipt.json", dict(context(__file__, D/"protocol.md",REFERENCE/"arithmetic.json",
          REFERENCE/"prior.json"), source_sha256_index=hash_file(source/"sha256.json"), passed=passed,
          n_checks=count, decimal_ms="0.1", results=results, source_commit=receipts["git_base"],
          scope="Offline exact decimal charge and raster audit of synthetic deliveries"))
    index(folder)
    print("passed", passed, "checks", count, "max discrepancy", max(x["max_vs_decimal"] for x in results.values()))
    return int(not passed)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--check",type=Path)
    a = p.parse_args()
    folder = fresh(a.output)
    raise SystemExit(verify(folder,a.check) if a.check else generate(folder))
