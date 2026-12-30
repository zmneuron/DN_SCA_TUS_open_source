"""Independent fault-injection audit for non-synthetic clamp-quality admission.

This audit constructs only registered-identity metadata and frozen current
arrays.  It never treats the fixtures as animal data and never starts the
neural backend.  Missing, review and reject quality records must fail before a
non-synthetic common axis can be accepted.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import ClampQuality, CommonSynapticTimeAxis


def _axis(epsc_quality, ipsc_quality):
    values_e = np.zeros(10, dtype="<f8")
    values_i = np.zeros(10, dtype="<f8")
    values_e.setflags(write=False)
    values_i.setflags(write=False)
    digest_e = hashlib.sha256(values_e.tobytes()).hexdigest()
    digest_i = hashlib.sha256(values_i.tobytes()).hexdigest()
    return CommonSynapticTimeAxis(
        animal_id="registered-animal", cell_id="registered-cell",
        recording_id="registered-recording", condition="D_sham", split="train",
        start_ms=0.0, duration_ms=1.0, dt_ms=0.1,
        epsc_outward_pA=values_e, ipsc_outward_pA=values_i,
        epsc_source_sha256="0" * 64, ipsc_source_sha256="1" * 64,
        epsc_array_sha256=digest_e, ipsc_array_sha256=digest_i,
        evidence_label="animal", epsc_sample_id="epsc-sample",
        ipsc_sample_id="ipsc-sample", registry_sha256="2" * 64,
        epsc_clamp_quality=epsc_quality, ipsc_clamp_quality=ipsc_quality,
    ).seal()


def _passing():
    return ClampQuality(-60.0, 5.0, 12.0, 0.4, 34.0).receipt()


def audit(output: Path) -> dict[str, object]:
    passing = _passing()
    cases = {
        "both_pass": (passing, passing, True),
        "missing_epsc": (None, passing, False),
        "review_epsc": ({**passing, "quality_label": "review"}, passing, False),
        "reject_ipsc": (passing, {**passing, "quality_label": "reject"}, False),
    }
    rows = []
    for name, (epsc, ipsc, expected) in cases.items():
        accepted = False
        error = None
        try:
            _axis(epsc, ipsc).validate()
            accepted = True
        except Exception as exc:  # expected for the negative controls
            error = f"{type(exc).__name__}: {exc}"
        if accepted is not expected:
            raise RuntimeError(f"fault injection case {name} did not meet expectation")
        rows.append({"case": name, "accepted": accepted, "expected": expected, "error": error})
    output.mkdir(parents=True, exist_ok=True)
    receipt = {
        "schema": "clamp-quality-gate-fault-injection/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_label": "engineering",
        "cases": rows,
        "passed_cases": sum(row["accepted"] == row["expected"] for row in rows),
        "case_count": len(rows),
        "network_runs_started": 0,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "claim_boundary": "Metadata admission fault injection only; no waveform or biological validation.",
    }
    (output / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    (output / "REPORT_zh.md").write_text(
        "# 非合成 EPSC/IPSC 质量门故障注入\n\n"
        "四个已登记身份的元数据夹具中，只有两个组件均为 `pass` 时允许进入共同轴。"
        "缺失、`review` 和 `reject` 均被 fail-closed 拒绝。该脚本没有启动神经后端，"
        "夹具不代表真实动物记录。\n\n"
        f"结果为 {receipt['passed_cases']}/{receipt['case_count']} 个预期判据通过。\n",
        encoding="utf-8",
    )
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.output), ensure_ascii=False))
