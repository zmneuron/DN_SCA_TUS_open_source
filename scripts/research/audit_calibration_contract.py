"""Audit the predeclared PC-LCN parameter and fitting contract."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from dn_sca_tus.full_network import (
    contract_receipt,
    fitting_gate,
    pc_lcn_parameter_contract,
    validate_parameter_set,
)
from scripts.research.network_artifacts import context, fresh, index, save


def run(folder: Path) -> int:
    folder = fresh(folder)
    rows = pc_lcn_parameter_contract()
    receipt = contract_receipt()
    checks: dict[str, bool] = {
        "all_rows_have_required_measurement": all(bool(row.required_measurement) for row in rows),
        "pc_factor_endpoints": (
            validate_parameter_set({"pc_effective_inhibition_factor": 0.0})["pc_effective_inhibition_factor"] == 0.0
            and validate_parameter_set({"pc_effective_inhibition_factor": 1.0})["pc_effective_inhibition_factor"] == 1.0
        ),
        "pc_factor_out_of_range_rejected": False,
        "boolean_rejected": False,
        "tus_gain_has_no_fabricated_upper_bound": (
            validate_parameter_set({"tus_signed_gain_pA_per_pa": 1e6})["tus_signed_gain_pA_per_pa"] == 1e6
        ),
        "fitting_is_animal_level": fitting_gate()["fit_unit"] == "animal",
        "required_competitors_present": set(fitting_gate()["required_competitors"]) == {
            "pc_inhibitory_release_loss", "mf_or_input_change", "intrinsic_change",
            "input_time_structure_change", "joint_change",
        },
        "boundary_closed": (
            fitting_gate()["biological_validation"] is False
            and fitting_gate()["animal_count"] == 0
            and fitting_gate()["real_samples"] == 0
        ),
    }
    try:
        validate_parameter_set({"pc_effective_inhibition_factor": 1.01})
    except ValueError:
        checks["pc_factor_out_of_range_rejected"] = True
    try:
        validate_parameter_set({"pc_effective_inhibition_factor": True})
    except ValueError:
        checks["boolean_rejected"] = True
    payload = {
        "schema": "pc-lcn-calibration-contract-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "contract": receipt,
        "checks": checks,
        "claim_boundary": (
            "This audit verifies parameter bounds, required measurements and animal-level fitting governance. "
            "It does not estimate SCA parameters, validate a TUS transfer, or establish biological efficacy."
        ),
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    if not all(checks.values()):
        raise RuntimeError(f"calibration contract gate failed: {checks}")
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# PC-LCN 参数合同审计\n\n"
        "本轮验证预声明参数边界、所需测量、动物级拟合单位和竞争机制清单。PC 抑制因子允许从健康参考 1 到完整丢失端点 0，"
        "但该区间不是任何 SCA 亚型的估计。TUS gain 不设置虚构的上限，必须由脑内声压、温升、细胞响应和感觉对照共同约束。\n\n"
        "所有 gate 通过，但 `real_samples=0`、`animal_count=0`、`biological_validation=false` 保持不变。\n",
        encoding="utf-8",
    )
    index(folder)
    print({"folder": str(folder), "checks": checks, "passed": True})
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))

