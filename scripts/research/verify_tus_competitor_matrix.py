"""Independent receipt and paired sentinel check for the TUS matrix."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (
    AcousticExposure, BidirectionalTUSRequest, CellTypeTransfer, FullNetworkRunner,
    build_default_manifest, cell_endpoints, evaluate_bidirectional_tus, roster,
    summarize_cells,
)
from dn_sca_tus.full_network.mechanism_profiles import pc_inhibitory_release_loss


TARGETS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")
POPS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L", "IO_L")
METRICS = ("firing_rate_hz", "cv2", "isi_cv", "long_pause_fraction")


def _transfers():
    return {
        "Lat_E_L": CellTypeTransfer("Lat_E_L", 0.02, 1, 100., 1000., .1, .8, "synthetic"),
        "Lat_I_local_L": CellTypeTransfer("Lat_I_local_L", .008, -1, 100., 1000., .1, .8, "synthetic"),
        "Lat_I_NO_L": CellTypeTransfer("Lat_I_NO_L", .004, -1, 100., 1000., .1, .8, "synthetic"),
    }


def _rerun(duration_ms: float):
    manifest = build_default_manifest()
    profile = pc_inhibitory_release_loss(factor=.80).to_profile(manifest)
    runner = FullNetworkRunner(manifest, seed=29, dt_ms=.1, exchange_ms=.5,
                               disease_profiles={"SCA_unspecified": profile})
    out = {}
    for mode in ("sham", "inhibit", "excite"):
        kwargs = {}
        if mode != "sham":
            request = BidirectionalTUSRequest(
                route="direct_lcn", mode=mode, pressure_pa=500., carrier_frequency_khz=480.,
                pulse_repetition_hz=1000., duty_cycle=.5, duration_ms=duration_ms,
                targets=TARGETS, synthetic_opt_in=True,
            )
            transfer = evaluate_bidirectional_tus(request, _transfers())
            kwargs.update(
                exposure=AcousticExposure("direct_lcn", 500., 480., 1000., .5, "Lat_E_L", stop_ms=duration_ms),
                tus_route_override="direct_lcn", tus_signed_current_pa=transfer.signed_current_pa,
                tus_current_evidence_label=transfer.evidence_label,
            )
        receipt, raw = runner.run_raw("D_sham" if mode == "sham" else "D_TUS", duration_ms=duration_ms, **kwargs)
        summary = summarize_cells(cell_endpoints(raw), roster(raw))
        out[mode] = {
            "tus_active_time_fraction": float(receipt.tus_active_time_fraction),
            "dynamic_backend_cells": int(receipt.dynamic_backend_cells),
            "biological_validation": bool(receipt.biological_validation),
            "animal_count": int(receipt.animal_count),
            "population": {
                pop: {metric: None if summary[pop].get(metric) is None or not np.isfinite(float(summary[pop][metric]))
                      else float(summary[pop][metric]) for metric in METRICS} for pop in POPS
            },
        }
    return out


def verify(receipt_path: Path, output_path: Path, *, duration_ms: float = 1000.) -> int:
    payload = json.loads(receipt_path.read_text(encoding="utf-8"))
    rows = payload["rows"]
    checks = {
        "schema": payload.get("schema") == "cycle17-tus-competitor-matrix/1",
        "row_count": len(rows) == 27,
        "unique_rows": len({(r["profile"], r["seed"], r["mode"]) for r in rows}) == 27,
        "fixed_graph": all(r["dynamic_backend_cells"] == 2576 for r in rows),
        "boundary": payload["real_samples"] == 0 and payload["animal_count"] == 0
        and payload["biological_validation"] is False
        and all(not r["biological_validation"] and r["animal_count"] == 0 for r in rows),
        "sham_zero": all(r["tus_active_time_fraction"] == 0.0 for r in rows if r["mode"] == "sham"),
        "active_half": all(r["tus_active_time_fraction"] == 0.5 for r in rows if r["mode"] != "sham"),
    }
    rerun = _rerun(duration_ms)
    sentinel = {r["mode"]: r for r in rows if r["profile"] == "PC_loss_only" and r["seed"] == 29}
    checks["sentinel_fixed_graph"] = all(r["dynamic_backend_cells"] == 2576 for r in rerun.values())
    checks["sentinel_boundary"] = all(not r["biological_validation"] and r["animal_count"] == 0 for r in rerun.values())
    checks["sentinel_exact_readout"] = all(
        (rerun[mode]["population"][pop][metric] is None and sentinel[mode]["population"][pop][metric] is None)
        or np.isclose(rerun[mode]["population"][pop][metric], sentinel[mode]["population"][pop][metric], rtol=0, atol=1e-12)
        for mode in ("sham", "inhibit", "excite") for pop in POPS for metric in METRICS
    )
    result = {
        "schema": "cycle17-tus-competitor-matrix-verification/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "receipt": str(receipt_path), "checks": checks, "sentinel": rerun,
        "claim_boundary": "Independent synthetic route receipt check only. No acoustic or biological validation.",
    }
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration-ms", type=float, default=1000.)
    args = parser.parse_args()
    raise SystemExit(verify(args.receipt, args.output, duration_ms=args.duration_ms))
