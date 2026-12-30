"""Audit the current conductance-only mechanism adapter boundary."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network.mechanistic_backend_adapter import (
    REQUIRED_CONDUCTANCE_RECEPTOR_PORTS,
    build_canonical_conductance_binding,
)
from dn_sca_tus.benchmark.dn_tus_schema import CELL_TYPES
from dn_sca_tus.stimulation.mechanistic_runtime import build_mechanistic_runtime_plan
from scripts.research.network_artifacts import context, fresh, index, save


PROTOCOL = Path("assets/protocols/dn_tus/mechanistic/enhancement_direct_gain.json")
RUNTIME = Path("src/dn_sca_tus/stimulation/mechanistic_runtime.py")
ADAPTER = Path("src/dn_sca_tus/full_network/mechanistic_backend_adapter.py")


def run(folder: Path) -> int:
    folder = fresh(folder)
    plan = build_mechanistic_runtime_plan(
        PROTOCOL,
        mode="direct_only",
        dt_ms=1.0,
        evidence_mode="hypothesis-only",
    )
    binding = build_canonical_conductance_binding(plan)
    waveform_checks = {
        cell_type: bool(
            waveform.times_ms.size > 0
            and np.isfinite(waveform.times_ms).all()
            and np.isfinite(waveform.g_fast_ns).all()
            and np.isfinite(waveform.g_k_us_ns).all()
            and np.isfinite(waveform.g_gaba_tonic_ns).all()
            and (waveform.g_fast_ns >= 0).all()
            and (waveform.g_k_us_ns >= 0).all()
            and (waveform.g_gaba_tonic_ns >= 0).all()
        )
        for cell_type, waveform in plan.waveforms.items()
    }
    checks = {
        "runtime_plan_built": plan.protocol_id == "dn_tus_mechanistic_enhancement_direct_gain_v2",
        "three_cell_types_present": set(plan.waveforms) == set(CELL_TYPES),
        "runtime_dt_positive": bool(np.isfinite(plan.dt_ms) and plan.dt_ms > 0.0),
        "waveforms_finite_nonnegative": all(waveform_checks.values()),
        "current_backend_transport_ready": binding.status == "ready_conductance_transport",
        "three_conductance_packets": len(binding.packets) == len(CELL_TYPES),
        "source_status_remains_blocked_hypothesis_only": (
            binding.receipt()["source_status"] == "blocked_hypothesis_only"
        ),
        "source_evidence_remains_hypothesis_only": (
            binding.receipt()["source_evidence_level"] == "hypothesis_only"
        ),
        "required_receptor_ports_declared": set(binding.receipt()["required_receptor_ports"])
        == set(REQUIRED_CONDUCTANCE_RECEPTOR_PORTS),
        "no_signed_current_fallback": binding.receipt()["legacy_signed_current_fallback"] is False,
        "no_membrane_current_transport": binding.receipt()["transport_is_membrane_current"] is False,
    }
    payload = {
        "schema": "mechanistic-backend-adapter-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(PROTOCOL, RUNTIME, ADAPTER),
        "protocol": str(PROTOCOL),
        "protocol_id": plan.protocol_id,
        "mode": plan.mode,
        "cell_types": sorted(plan.waveforms),
        "waveform_checks": waveform_checks,
        "binding": binding.receipt(),
        "checks": checks,
        "claim_boundary": (
            "The current mechanism runtime emits conductance-only hypothesis waveforms and the canonical "
            "backend can transport them through explicit conductance ports. The source protocol remains "
            "blocked_hypothesis_only, with no signed-current fallback. This is an engineering adapter "
            "audit, not biological validation or a calibrated TUS response."
        ),
        "global_boundary": {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
            "scientific_completion": False,
        },
    }
    if not all(checks.values()):
        raise RuntimeError(f"mechanistic adapter audit failed: {checks}")
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# 机制 runtime 到 canonical backend 适配边界审计\n\n"
        "使用当前 hypothesis-only enhancement protocol 生成三类 DN 的 conductance waveform。"
        "当前 C backend 通过显式 conductance receptor ports 接收三类 packet，adapter 不把 conductance 转成 "
        "signed current。协议来源仍为 blocked_hypothesis_only / hypothesis_only，因此 ready transport 只代表工程 ABI。\n\n"
        "该收据不能证明真实 LCN 细胞响应、声学标定或 TUS 疗效。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps({"folder": str(folder), "checks": checks, "passed": True}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
