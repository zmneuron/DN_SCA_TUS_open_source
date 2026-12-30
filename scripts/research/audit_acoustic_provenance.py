"""Audit the measured ultrasound prior and its claim boundary."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from dn_sca_tus.full_network.tus import load_measured_field_prior
from dn_sca_tus.full_network.spec import build_default_manifest


ROOT = Path(__file__).resolve().parents[2]
LOAD_RECEIPT = ROOT / "research/full_network_rebuild_20261219/ultrasound_prior_load_receipt.json"
RAW_AUDIT_RECEIPT = ROOT / "research/ultrasound_parameter_audit_20261219/receipt.json"


def build(output: Path) -> dict:
    prior = load_measured_field_prior(RAW_AUDIT_RECEIPT)
    load_receipt = json.loads(LOAD_RECEIPT.read_text(encoding="utf-8"))
    if load_receipt.get("validated") is not True or load_receipt.get("source_sha256") != hashlib.sha256(RAW_AUDIT_RECEIPT.read_bytes()).hexdigest():
        raise ValueError("prior-load receipt does not match the raw audit receipt")
    manifest = build_default_manifest()
    routes = {route.route: route for route in manifest.tus_routes}
    direct = routes["direct_lcn"]
    if direct.pressure_pa is not None or direct.pulse_repetition_hz is not None or direct.duty_cycle is not None:
        raise ValueError("manifest unexpectedly contains uncalibrated treatment parameters")
    if direct.evidence_tier != "pending" or direct.mechanism != "cell_type_transfer_pending":
        raise ValueError("direct route evidence was upgraded without calibration")
    output.mkdir(parents=True, exist_ok=True)
    receipt = {
        "schema": "acoustic-provenance-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_label": "engineering_measured_field_prior",
        "biological_validation": False,
        "network_runs": 0,
        "real_samples": 0,
        "prior_load_receipt": LOAD_RECEIPT.relative_to(ROOT).as_posix(),
        "prior_load_receipt_sha256": hashlib.sha256(LOAD_RECEIPT.read_bytes()).hexdigest(),
        "raw_inventory_receipt": RAW_AUDIT_RECEIPT.relative_to(ROOT).as_posix(),
        "raw_inventory_receipt_sha256": hashlib.sha256(RAW_AUDIT_RECEIPT.read_bytes()).hexdigest(),
        "prior": {
            "center_frequency_mhz": prior.center_frequency_mhz,
            "nominal_frequency_mhz": prior.nominal_frequency_mhz,
            "xy_output_range_mv": list(prior.xy_output_range_mv),
            "xz_output_range_mv": list(prior.xz_output_range_mv),
            "skull_attenuation_factor": prior.skull_attenuation_factor,
        },
        "manifest_boundary": {
            "direct_route_pressure_pa": direct.pressure_pa,
            "direct_route_prf_hz": direct.pulse_repetition_hz,
            "direct_route_duty_cycle": direct.duty_cycle,
            "direct_route_evidence_tier": direct.evidence_tier,
            "direct_route_mechanism": direct.mechanism,
        },
        "allowed_interpretation": [
            "use the measured frequency and reported field ranges as engineering metadata",
            "retain the skull-sheet ratio as a sensitivity prior only",
        ],
        "blocked_interpretation": [
            "do not convert mV output directly into intracranial Pa",
            "do not infer temperature rise from the field prior",
            "do not fit cell-type transfer functions or treatment dose",
            "do not infer direct DN neural response or efficacy",
        ],
    }
    (output / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = [
        "# Acoustic provenance audit",
        "",
        "The attached ultrasound archive is accepted as a measured field prior only.",
        "",
        f"- Center frequency: {prior.center_frequency_mhz} MHz.",
        f"- Nominal frequency: {prior.nominal_frequency_mhz} MHz.",
        f"- XY reported output range: {prior.xy_output_range_mv[0]}–{prior.xy_output_range_mv[1]} mV.",
        f"- XZ reported output range: {prior.xz_output_range_mv[0]}–{prior.xz_output_range_mv[1]} mV.",
        f"- Skull-sheet attenuation factor: {prior.skull_attenuation_factor}.",
        "",
        "The current manifest still leaves direct-route pressure, PRF and duty cycle unset and labels the cellular transfer function as pending. No pressure calibration, temperature record or cell-specific neural response is present in this audit.",
        "",
        "The machine-readable receipt is `receipt.json`.",
        "",
    ]
    (output / "REPORT_zh.md").write_text("\n".join(report), encoding="utf-8")
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.output)
    print(json.dumps({"output": str(args.output), "schema": result["schema"],
                      "evidence_label": result["evidence_label"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
