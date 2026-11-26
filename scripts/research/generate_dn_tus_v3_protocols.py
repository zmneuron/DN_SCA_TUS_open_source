from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = ROOT / "assets/protocols/dn_tus/mechanistic"
OUTPUT_DIR = ROOT / "assets/protocols/dn_tus/mechanistic_v3"
BASELINE = ROOT / "models/mainline/normal_v2_parameters.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    sensory_assets = {
        "auditory": {
            "path": "../../../calibration/dn_tus/mechanistic/ultrasound_auditory_drive.json",
            "sha256": "7528de3ddac4660eac59670f987b7e4ad360a204c58d93c9580233f05d3d39db",
            "evidence_level": "hypothesis_only",
        },
        "vestibular": {
            "path": "../../../calibration/dn_tus/mechanistic/ultrasound_vestibular_drive.json",
            "sha256": "f390af7c0ced9d2da098e6ac8d5800fc98d9c392ea8b41721df698f436e66034",
            "evidence_level": "hypothesis_only",
        },
        "somatosensory": {
            "path": "../../../calibration/dn_tus/mechanistic/ultrasound_somatosensory_drive.json",
            "sha256": "cfc30fabf526c7e1fbbd10f4f19472aa5b9879e5cfe06165d30114dab30233a2",
            "evidence_level": "hypothesis_only",
        },
    }
    refined_channels = {
        "dn_excitatory_glutamatergic": (
            "../../../calibration/dn_tus/mechanistic_v3/dn_excitatory_glutamatergic_channels.json",
            "89ceffa6da7ca6315d5ef7134a3d2e23d0524dbecce208c58600caa3ebf58a8e",
        ),
        "dn_inhibitory_local": (
            "../../../calibration/dn_tus/mechanistic_v3/dn_inhibitory_local_channels.json",
            "8bae59815ac373f0b0d8e9758a82ccdf755c569df4248443f8be7137dbcda6be",
        ),
        "dn_inhibitory_nucleo_olivary": (
            "../../../calibration/dn_tus/mechanistic_v3/dn_inhibitory_nucleo_olivary_channels.json",
            "a5f343f91c8e916d06d3832eb33ed0d30d9a369f9fd07ed35893b8bc874c7bde",
        ),
    }
    for source_name, output_name in (
        ("enhancement_direct_gain.json", "enhancement_direct_fast_v3.json"),
        ("suppression_slow_tonic_gaba.json", "suppression_local_or_tonic_v3.json"),
        ("biphasic_enhancement_post_suppression.json", "biphasic_enhancement_then_post_suppression_v3.json"),
    ):
        payload = json.loads((SOURCE_DIR / source_name).read_text(encoding="utf-8"))
        payload["schema_version"] = 3
        payload["protocol_id"] = payload["protocol_id"].replace("_v2", "_v3")
        payload["supported_modes"] = [
            "direct_only",
            "auditory_only",
            "vestibular_only",
            "somatosensory_only",
            "sensory_combined",
            "direct_plus_sensory",
            "all_off",
        ]
        payload["execution_mode"] = "direct_only"
        payload.pop("sensory_drive_asset", None)
        payload["sensory_route_assets"] = sensory_assets
        payload["channel_assets"] = {
            cell_type: {
                "path": path,
                "sha256": digest,
                "evidence_level": "hypothesis_only",
            }
            for cell_type, (path, digest) in refined_channels.items()
        }
        payload["normal_baseline_hash"] = sha256(BASELINE)
        payload["evidence_tiers"] = {
            "anatomy": "engineering_only",
            "dn_cell_response": "tier_c",
            "auditory": "tier_c",
            "vestibular": "tier_c",
            "somatosensory": "tier_c",
        }
        payload["uncertainty_set"] = {
            "source": "hypothesis_only_cross_region_prior",
            "parameter_samples": 20,
            "leave_one_source_out": True,
        }
        payload["claim_boundary"] = (
            "Research-only v3 conductance model. Three sensory routes are independent proxies; "
            "no direct DN subtype validation or formal acoustic targeting claim."
        )
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / output_name).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
