"""Audit separation between legacy TUS transport paths.

This audit deliberately exercises two engineering paths that must remain
distinct in the current project:

* ``ExposureSchedule`` with the historical synthetic EX conductance fixture;
* the explicit signed population-current compatibility path.

It also checks that the new conductance-only mechanism adapter is ready only
as an engineering transport and that the thermal route remains fail closed.
No result is a biological or therapeutic claim.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.mechanistic_backend_adapter import build_canonical_conductance_binding
from dn_sca_tus.full_network.thermal_route import ThermalExposure, evaluate_thermal_route
from dn_sca_tus.stimulation.mechanistic_runtime import build_mechanistic_runtime_plan
from scripts.research.network_artifacts import context, fresh, index, save


PROTOCOL = Path("assets/protocols/dn_tus/mechanistic/enhancement_direct_gain.json")
RUNTIME = Path("src/dn_sca_tus/stimulation/mechanistic_runtime.py")
ADAPTER = Path("src/dn_sca_tus/full_network/mechanistic_backend_adapter.py")
MANIFEST = Path("src/dn_sca_tus/full_network/manifest_v2.json")


def run(folder: Path) -> int:
    folder = fresh(folder)
    manifest = build_default_manifest()
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    runner = FullNetworkRunner(manifest, seed=20261219, dt_ms=0.1, exchange_ms=0.5)

    generic = runner.run(
        "D_TUS", duration_ms=1.0, exposure=exposure, tus_gain_nS_per_pa=1e-5,
        synthetic_opt_in=True,
    )
    signed = runner.run(
        "D_TUS", duration_ms=1.0, exposure=exposure,
        tus_signed_current_pa={"Lat_E_L": 5.0},
        tus_current_evidence_label="synthetic",
    )
    healthy = runner.run(
        "H_TUS", duration_ms=1.0, exposure=exposure, tus_gain_nS_per_pa=1e-5,
        synthetic_opt_in=True,
    )

    plan = build_mechanistic_runtime_plan(
        PROTOCOL, mode="direct_only", dt_ms=1.0, evidence_mode="hypothesis-only",
    )
    binding = build_canonical_conductance_binding(plan)
    thermal = evaluate_thermal_route(
        ThermalExposure(
            delta_t_trace_id=None,
            calibration_id=None,
            target_populations=("Lat_E_L",),
            evidence_sha256=None,
            protocol_sha256=None,
            method=None,
            evidence_label=None,
            max_delta_t_c=None,
        )
    )

    checks = {
        "manifest_routes_are_four_canonical_routes": {
            route.route for route in manifest.tus_routes
        } == {"sham", "direct_lcn", "sensory_auditory", "off_focus"},
        "generic_path_is_explicit_synthetic_conductance": (
            generic.exposure_delivery["status"] == "synthetic_excitatory_conductance"
        ),
        "generic_path_has_no_signed_current": (
            generic.tus_signed_current_pa == {}
            and generic.tus_signed_current_delivery["neural_steps"] == 0
        ),
        "signed_path_is_explicit_synthetic_current": (
            signed.tus_current_evidence_label == "synthetic"
            and signed.tus_signed_current_pa == {"Lat_E_L": 5.0}
            and signed.tus_signed_current_delivery["active_steps"] == 5
        ),
        "signed_path_has_zero_generic_conductance": (
            signed.exposure_delivery["status"] == "synthetic_zero_drive"
            and signed.exposure_delivery["gain_nS_per_pa"] == 0.0
        ),
        "neutral_disease_profile_is_explicit": (
            generic.disease_profile == "SCA_unspecified"
            and generic.disease_status == "unparameterized_neutral"
            and generic.spike_sha256 == healthy.spike_sha256
        ),
        "behavior_is_missing_not_zero": all(
            receipt.behavior["incomplete"] is True
            and receipt.behavior["valid_steps"] == 0
            for receipt in (generic, signed, healthy)
        ),
        "adapter_is_engineering_conductance_only": (
            binding.status in {"ready_conductance_transport", "blocked_backend_capability"}
            and binding.receipt()["transport_is_membrane_current"] is False
            and (
                binding.status == "blocked_backend_capability"
                or len(binding.packets) == 3
            )
        ),
        "adapter_has_no_signed_current_fallback": (
            binding.receipt()["legacy_signed_current_fallback"] is False
            and binding.receipt()["transport_is_membrane_current"] is False
        ),
        "thermal_route_is_fail_closed": (
            thermal.status == "blocked"
            and thermal.signed_current_pa == {}
            and thermal.conductances_nS == {}
        ),
        "global_boundary": (
            generic.biological_validation is False
            and generic.animal_count == 0
        ),
    }
    payload = {
        "schema": "tus-path-isolation-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(PROTOCOL, RUNTIME, ADAPTER, MANIFEST, Path(__file__)),
        "manifest_sha256": context(MANIFEST)["source_sha256"][MANIFEST.as_posix()],
        "generic_receipt": generic.__dict__,
        "signed_receipt": signed.__dict__,
        "healthy_receipt": healthy.__dict__,
        "adapter": binding.receipt(),
        "thermal": thermal.receipt(),
        "checks": checks,
        "passed": all(checks.values()),
        "claim_boundary": (
            "The audit proves only that the historical synthetic EX conductance fixture, the explicit "
            "signed-current compatibility path, the conductance-only adapter, and the thermal contract "
            "remain separated. It does not validate LCN physiology, SCA mechanisms, acoustic dose, TUS "
            "efficacy or behavior."
        ),
        "global_boundary": {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
            "scientific_completion": False,
        },
    }
    if not payload["passed"]:
        raise RuntimeError(f"TUS path isolation audit failed: {checks}")
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# TUS 路径隔离审计\n\n"
        "当前旧 EX conductance 工程路径、signed-current 兼容路径、新机制 adapter 和 thermal contract "
        "均按不同权限记录。EX 路径只标记为 synthetic_excitatory_conductance，signed-current 路径只在显式 "
        "synthetic 标签下运行。连续 TUS conductance adapter 即使 ready 也只代表工程递送，thermal route "
        "仍 fail-closed。\n\n"
        "该收据是工程边界验证，不是 LCN 生理、SCA 机制、声学剂量、疗效或行为验证。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps({"folder": str(folder), "checks": checks, "passed": True}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
