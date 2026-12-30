"""Audit signed TUS transfer directions and carrier-frequency gating."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from dn_sca_tus.full_network import BidirectionalTUSRequest, CellTypeTransfer, evaluate_bidirectional_tus
from scripts.research.network_artifacts import context, fresh, index, save


def run(folder: Path) -> int:
    folder = fresh(folder)
    rows = {
        target: CellTypeTransfer(target, gain, polarity, 100., 1000., .1, .8,
                                 "synthetic", None, 100., 1000.)
        for target, gain, polarity in (
            ("Lat_E_L", .02, 1), ("Lat_I_local_L", .008, -1), ("Lat_I_NO_L", .004, -1)
        )
    }
    base = dict(route="direct_lcn", pressure_pa=500., carrier_frequency_khz=480.,
                pulse_repetition_hz=1000., duty_cycle=.5, duration_ms=100.,
                targets=tuple(rows), synthetic_opt_in=True)
    results = {}
    for mode in ("excite", "inhibit"):
        result = evaluate_bidirectional_tus(BidirectionalTUSRequest(mode=mode, **base), rows)
        results[mode] = result.receipt()
    out_of_band = evaluate_bidirectional_tus(
        BidirectionalTUSRequest(carrier_frequency_khz=1200., mode="excite", **{k: v for k, v in base.items() if k != "carrier_frequency_khz"}),
        rows,
    )
    results["out_of_band_frequency"] = out_of_band.receipt()
    missing = evaluate_bidirectional_tus(
        BidirectionalTUSRequest(mode="excite", **base), {"Lat_E_L": rows["Lat_E_L"]}
    )
    results["missing_transfer"] = missing.receipt()
    payload = {
        "schema": "tus-transfer-gate-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "results": results,
        "checks": {
            "excite_inhibit_are_opposite": all(
                results["excite"]["signed_current_pa"][target]
                == -results["inhibit"]["signed_current_pa"][target]
                for target in rows
            ),
            "out_of_band_zero": all(value == 0.0 for value in results["out_of_band_frequency"]["signed_current_pa"].values()),
            "missing_fails_closed": results["missing_transfer"]["status"] == "unparameterized_missing_cell_transfer",
        },
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "claim_boundary": "Synthetic transfer-gate arithmetic only. No acoustic or cellular calibration.",
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# TUS 双向 transfer gate 审计\n\n"
        "本轮固定 480 kHz、500 Pa、1000 Hz、50% duty 的合成请求，核对 excite/inhibit 的带符号响应，"
        "并验证超出 100–1000 kHz 工程载频域时响应为零、缺少细胞 transfer 时 fail-closed。"
        "这些结果只验证接口方向和边界。\n",
        encoding="utf-8")
    index(folder)
    print(json.dumps(payload["checks"], ensure_ascii=False))
    return 0 if all(payload["checks"].values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))

