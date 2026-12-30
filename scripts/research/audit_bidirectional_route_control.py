"""Run an explicitly synthetic direct-LCN TUS bidirectional route probe.

The probe exercises the signed cell-type transfer interface for excite and
inhibit modes on the same fixed scaffold.  It is deliberately a software
contract test.  The transfer rows are synthetic fixtures and must never be
reported as calibrated pressure-response values.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dn_sca_tus.full_network import (
    BidirectionalTUSRequest,
    CellTypeTransfer,
    build_default_manifest,
    run_bidirectional_route_control,
)
from scripts.research.network_artifacts import context, fresh, index, save


TARGETS = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")


def transfers() -> dict[str, CellTypeTransfer]:
    return {
        "Lat_E_L": CellTypeTransfer("Lat_E_L", 0.02, 1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
        "Lat_I_local_L": CellTypeTransfer("Lat_I_local_L", 0.008, -1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
        "Lat_I_NO_L": CellTypeTransfer("Lat_I_NO_L", 0.004, -1, 100.0, 1000.0, 0.1, 0.8, "synthetic"),
    }


def run(folder: Path) -> int:
    folder = fresh(folder)
    base = dict(
        route="direct_lcn",
        pressure_pa=500.0,
        carrier_frequency_khz=480.0,
        pulse_repetition_hz=1000.0,
        duty_cycle=0.5,
        duration_ms=1.0,
        targets=TARGETS,
        synthetic_opt_in=True,
    )
    rows = transfers()
    manifest = build_default_manifest()
    probes = {}
    # The runner still schedules one representative field target.  The
    # explicit opt-in is therefore part of this synthetic audit contract.
    # Keep the omitted-opt-in failure as a negative check instead of silently
    # weakening the route-coverage guard.
    negative_request = BidirectionalTUSRequest(mode="excite", **base)
    try:
        run_bidirectional_route_control(
            manifest, request=negative_request, transfers=rows, seed=7
        )
    except ValueError as exc:
        representative_guard = "representative-only opt-in" in str(exc)
    else:
        representative_guard = False
    for mode in ("excite", "inhibit"):
        request = BidirectionalTUSRequest(mode=mode, **base)
        probes[mode] = run_bidirectional_route_control(
            manifest, request=request, transfers=rows, seed=7,
            allow_representative_only_synthetic=True,
        )

    excite = probes["excite"]["request"]
    inhibit = probes["inhibit"]["request"]
    active_e = probes["excite"]["receipts"]["direct_lcn"]
    active_i = probes["inhibit"]["receipts"]["direct_lcn"]
    sham_e = probes["excite"]["receipts"]["sham"]
    sham_i = probes["inhibit"]["receipts"]["sham"]
    checks = {
        "same_scaffold": all(
            probes[mode]["receipts"]["direct_lcn"]["dynamic_backend_edges"] == 70876
            and probes[mode]["receipts"]["direct_lcn"]["dynamic_backend_cells"] == 2576
            for mode in probes
        ),
        "signed_currents_opposite": all(
            excite["signed_current_pa"][target] == -inhibit["signed_current_pa"][target]
            for target in TARGETS
        ),
        "all_targets_present": set(excite["signed_current_pa"]) == set(TARGETS),
        "active_gate_present": active_e["tus_active_time_fraction"] == 0.5
        and active_i["tus_active_time_fraction"] == 0.5,
        "sham_has_no_tus_blocks": sham_e["tus_active_blocks"] == 0 and sham_i["tus_active_blocks"] == 0,
        "synthetic_boundary": all(
            probes[mode]["receipts"]["direct_lcn"]["biological_validation"] is False
            and probes[mode]["receipts"]["direct_lcn"]["evidence_label"]
            in {"engineering", "engineering_unparameterized_disease"}
            and probes[mode]["request"]["evidence_label"] == "synthetic"
            for mode in probes
        ),
        "representative_only_guard_is_explicit": representative_guard,
        "coverage_ledger_is_present": all(
            probes[mode]["receipts"]["direct_lcn"]["tus_field_coverage"][
                "multi_population_field_implemented"
            ] is False
            and probes[mode]["receipts"]["direct_lcn"]["tus_field_coverage"][
                "representative_only_synthetic_opt_in"
            ] is True
            for mode in probes
        ),
    }
    payload = {
        "schema": "bidirectional-route-control-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "checks": checks,
        "probes": probes,
        "claim_boundary": (
            "Synthetic signed direct-LCN route probe on one fixed scaffold. Excite and inhibit are"
            " opposite current conventions under the declared transfer rows. This does not calibrate"
            " pressure, identify a direct cellular mechanism, or establish SCA/TUS efficacy."
        ),
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    if not all(checks.values()):
        raise RuntimeError(f"bidirectional route checks failed: {checks}")
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# TUS 双向 direct-LCN 路线工程审计\n\n"
        "本轮在相同固定 scaffold、相同声学时序和相同 seed 下分别运行 synthetic `excite` 与 `inhibit`。"
        "Lat_E、Lat_I_local 和 Lat_I_NO 各自使用独立 transfer 行，电流符号逐目标相反。sham 不产生 TUS block，"
        "所有结果均保留为 engineering/synthetic，不表示脑内声压、细胞响应或治疗效果。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps(checks, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
