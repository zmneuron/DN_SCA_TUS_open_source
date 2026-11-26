from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ..assets import sha256_file
from .schema import EmgReadoutModel, FeatureDomain, GlmHead, model_from_dict


class EmgModelAssetError(ValueError):
    pass


def load_emg_readout_model(
    model_path: Path | str,
    manifest_path: Path | str | None = None,
) -> EmgReadoutModel:
    path = Path(model_path).expanduser().resolve()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EmgModelAssetError(f"Cannot load EMG readout model: {path}") from exc
    if manifest_path is not None:
        manifest_file = Path(manifest_path).expanduser().resolve()
        try:
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise EmgModelAssetError(f"Cannot load EMG readout manifest: {manifest_file}") from exc
        if int(manifest.get("schema_version", -1)) != 1:
            raise EmgModelAssetError("Unsupported EMG readout manifest schema")
        if manifest.get("asset_type") != "dn_e_to_emg_nonfeedback_glm":
            raise EmgModelAssetError("Unexpected EMG readout asset_type")
        observed = sha256_file(path)
        if manifest.get("sha256") != observed:
            raise EmgModelAssetError("EMG readout model SHA-256 mismatch")
        if manifest.get("evidence_level") != payload.get("evidence_level"):
            raise EmgModelAssetError("EMG readout evidence level does not match manifest")
        if manifest.get("source_data_sha256") != payload.get("source_data_sha256"):
            raise EmgModelAssetError("EMG source-data SHA-256 does not match manifest")
    try:
        return model_from_dict(payload)
    except (KeyError, TypeError, ValueError) as exc:
        raise EmgModelAssetError(f"Invalid EMG readout model: {exc}") from exc


def default_hypothesis_model() -> EmgReadoutModel:
    provenance = {
        "basis": "mechanism-informed numerical placeholder; not fitted to DN-subtype ultrasound EMG data",
        "created_utc": "2026-07-16",
        "feature_order": [
            "dn_e_rate_hz",
            "dn_e_burst_fraction",
            "dn_e_locking_value",
            "dn_e_rebound_peak_hz",
        ],
    }
    source_hash = hashlib.sha256(
        json.dumps(provenance, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    model = EmgReadoutModel(
        model_id="research.dn_e_emg_hypothesis_v1",
        status="hypothesis_only",
        evidence_level="hypothesis_only",
        source_data_sha256=source_hash,
        feature_mean=(50.0, 0.10, 0.20, 60.0),
        feature_scale=(20.0, 0.10, 0.20, 25.0),
        feature_domain=FeatureDomain(
            lower=(10.0, 0.0, 0.0, 10.0),
            upper=(100.0, 0.50, 0.80, 140.0),
            require_convex_hull=False,
        ),
        event_head=GlmHead(
            link="logit",
            intercept=-1.25,
            coefficients=(0.70, 0.35, 0.40, 0.25),
            output_range=(0.001, 0.999),
        ),
        amplitude_head=GlmHead(
            link="log",
            intercept=0.0,
            coefficients=(0.18, 0.20, 0.10, 0.12),
            output_range=(0.05, 20.0),
        ),
        latency_head=GlmHead(
            link="log",
            intercept=3.4,
            coefficients=(-0.15, -0.05, -0.08, -0.10),
            output_range=(5.0, 250.0),
        ),
        source_ids=("HYPOTHESIS:DN_E_TO_EMG_V1",),
        metadata={
            **provenance,
            "feedback_to_network": False,
            "formal_candidate_eligible": False,
            "amplitude_unit": "normalized_a.u.",
        },
    )
    model.validate()
    return model
