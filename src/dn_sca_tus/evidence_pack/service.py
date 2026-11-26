from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path

from ..assets import sha256_file
from .schema import (
    DN54_BLOCK_TARGETS,
    EvidencePackError,
    EvidencePackManifest,
    parse_evidence_pack_manifest,
)


class EvidencePackImportError(RuntimeError):
    pass


def load_evidence_pack_manifest(path: Path | str) -> EvidencePackManifest:
    manifest_path = Path(path).expanduser().resolve()
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidencePackImportError(
            f"Cannot read DN-TUS evidence-pack manifest: {manifest_path}"
        ) from exc
    if not isinstance(payload, dict):
        raise EvidencePackImportError("Evidence-pack manifest root must be an object")
    try:
        return parse_evidence_pack_manifest(payload)
    except EvidencePackError as exc:
        raise EvidencePackImportError(f"Evidence-pack validation failed: {exc}") from exc


def _verify_source(path: Path, expected_sha256: str, label: str) -> None:
    if not path.is_file():
        raise EvidencePackImportError(f"Missing {label}: {path}")
    observed = sha256_file(path)
    if observed != expected_sha256:
        raise EvidencePackImportError(
            f"{label} hash mismatch: expected {expected_sha256}, observed {observed}"
        )


def _verify_formal_acoustic_audit(path: Path, asset_id: str) -> None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidencePackImportError(
            f"Cannot read formal acoustic audit for {asset_id}: {path}"
        ) from exc
    gates = payload.get("gates", {}) if isinstance(payload, dict) else {}
    required = {
        "formal_acoustic_provenance_gate_fail_closed",
        "current_formal_DN_acoustic_provenance_available",
        "formal_registered_DN_acoustic_field_available",
    }
    failed = sorted(name for name in required if gates.get(name) is not True)
    if failed:
        raise EvidencePackImportError(
            f"Formal acoustic audit for {asset_id} has closed gates: "
            + ", ".join(failed)
        )


def import_evidence_pack(manifest_path: Path | str, output_dir: Path | str) -> dict:
    source_manifest = Path(manifest_path).expanduser().resolve()
    manifest = load_evidence_pack_manifest(source_manifest)
    destination = Path(output_dir).expanduser().resolve()
    if destination.exists():
        raise EvidencePackImportError(f"Evidence-pack output already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=str(destination.parent))
    )
    imported_records: list[dict] = []
    try:
        raw_root = staging / "raw"
        license_root = staging / "licenses"
        dn54_root = staging / "dn54_data_pack"
        local_dose_asset_root = staging / "local_dose_assets"
        raw_root.mkdir(parents=True)
        imported_local_dose_assets: list[dict] = []
        for asset in manifest.local_dose_assets:
            asset_source = (source_manifest.parent / asset.source_path).resolve()
            _verify_source(asset_source, asset.sha256, f"local-dose asset {asset.asset_id}")
            asset_destination = local_dose_asset_root / asset.asset_id / asset_source.name
            asset_destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(asset_source, asset_destination)
            os.chmod(asset_destination, 0o444)
            normalized_asset = asdict(asset)
            normalized_asset["source_path"] = str(asset_destination.relative_to(staging))
            if asset.formal_acoustic_audit_path is not None:
                audit_source = (
                    source_manifest.parent / asset.formal_acoustic_audit_path
                ).resolve()
                _verify_source(
                    audit_source,
                    str(asset.formal_acoustic_audit_sha256),
                    f"formal acoustic audit for {asset.asset_id}",
                )
                _verify_formal_acoustic_audit(audit_source, asset.asset_id)
                audit_destination = (
                    local_dose_asset_root / asset.asset_id / audit_source.name
                )
                shutil.copyfile(audit_source, audit_destination)
                os.chmod(audit_destination, 0o444)
                normalized_asset["formal_acoustic_audit_path"] = str(
                    audit_destination.relative_to(staging)
                )
            normalized_asset["license"]["license_file"] = (
                str(normalized_asset["license"]["license_file"])
                if normalized_asset["license"]["license_file"] is not None
                else None
            )
            imported_local_dose_assets.append(normalized_asset)
        for record in manifest.records:
            trace_source = (source_manifest.parent / record.trace_path).resolve()
            _verify_source(trace_source, record.trace_sha256, f"trace for {record.record_id}")
            record_dir = raw_root / record.record_id
            record_dir.mkdir(parents=True)
            trace_destination = record_dir / trace_source.name
            shutil.copyfile(trace_source, trace_destination)
            os.chmod(trace_destination, 0o444)

            copied_license = None
            if record.license.license_file is not None:
                license_source = (
                    source_manifest.parent / record.license.license_file
                ).resolve()
                _verify_source(
                    license_source,
                    str(record.license.license_sha256),
                    f"license for {record.record_id}",
                )
                license_root.mkdir(exist_ok=True)
                license_destination = license_root / f"{record.record_id}-{license_source.name}"
                shutil.copyfile(license_source, license_destination)
                os.chmod(license_destination, 0o444)
                copied_license = str(license_destination.relative_to(staging))

            normalized = asdict(record)
            normalized["trace_path"] = str(trace_destination.relative_to(staging))
            normalized["license"]["license_file"] = copied_license
            normalized["windows_ms"] = {
                name: list(interval) for name, interval in record.windows_ms.items()
            }
            imported_records.append(normalized)

        imported_blocks: list[dict] = []
        for block in manifest.dn54_blocks:
            block_source = (source_manifest.parent / block.source_path).resolve()
            _verify_source(block_source, block.sha256, f"DN54 block {block.block}")
            block_destination = dn54_root / DN54_BLOCK_TARGETS[block.block]
            block_destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(block_source, block_destination)
            os.chmod(block_destination, 0o444)
            license_payload = asdict(block.license)
            if license_payload["license_file"] is not None:
                license_payload["license_file"] = str(license_payload["license_file"])
            imported_blocks.append(
                {
                    "block": block.block,
                    "path": str(block_destination.relative_to(staging)),
                    "sha256": block.sha256,
                    "provenance_type": block.provenance_type,
                    "license": license_payload,
                }
            )

        normalized_manifest = {
            "schema_version": manifest.schema_version,
            "pack_id": manifest.pack_id,
            "preregistration_id": manifest.preregistration_id,
            "study_stage": manifest.study_stage,
            "evidence_mode": manifest.evidence_mode,
            "records": imported_records,
            "local_dose_assets": imported_local_dose_assets,
            "dn54_blocks": imported_blocks,
        }
        (staging / "normalized_manifest.json").write_text(
            json.dumps(normalized_manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        hash_inventory = {
            record["record_id"]: record["trace_sha256"] for record in imported_records
        }
        hash_inventory.update(
            {
                f"local_dose_asset:{asset.asset_id}": asset.sha256
                for asset in manifest.local_dose_assets
            }
        )
        hash_inventory.update(
            {
                f"formal_acoustic_audit:{asset.asset_id}": str(
                    asset.formal_acoustic_audit_sha256
                )
                for asset in manifest.local_dose_assets
                if asset.formal_acoustic_audit_sha256 is not None
            }
        )
        (staging / "hash_inventory.json").write_text(
            json.dumps(hash_inventory, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        report = {
            "schema_version": 1,
            "status": "imported",
            "passed": True,
            "pack_id": manifest.pack_id,
            "study_stage": manifest.study_stage,
            "evidence_mode": manifest.evidence_mode,
            "record_count": len(imported_records),
            "animal_count": len({record.animal_id for record in manifest.records}),
            "cell_count": len({record.cell_id for record in manifest.records}),
            "cell_types": sorted({record.cell_type for record in manifest.records}),
            "conditions": sorted({record.condition for record in manifest.records}),
            "splits": sorted({record.split for record in manifest.records}),
            "local_dose_assets": sorted(
                asset.asset_id for asset in manifest.local_dose_assets
            ),
            "dn54_blocks": sorted(block.block for block in manifest.dn54_blocks),
            "missing_dn54_blocks": sorted(
                set(DN54_BLOCK_TARGETS).difference(block.block for block in manifest.dn54_blocks)
            ),
            "formal_dn54_input_allowed": (
                manifest.evidence_mode == "formal"
                and {block.block for block in manifest.dn54_blocks} == set(DN54_BLOCK_TARGETS)
            ),
            "dn54_data_pack_dir": str(destination / "dn54_data_pack"),
            "claim_boundary": (
                "Successful import proves schema, provenance and hash compliance only; "
                "it does not prove a biological mechanism or candidate readiness."
            ),
        }
        (staging / "import_report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        staging.rename(destination)
        report["output_dir"] = str(destination)
        return report
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
