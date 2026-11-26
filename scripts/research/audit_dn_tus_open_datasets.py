#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any

import h5py


DANDI_DATASETS = (
    "dandi-000173-tfus-s1",
    "dandi-000955-tfus-camkii-s1",
    "dandi-001200-tfus-camkii-pv-s1-pom",
    "dandi-000945-awake-s1-tfus",
    "dandi-001199-s1-pom-tfus",
)
GEO_DATASET = "geo-gse184385-counts"
DN_SUBTYPES = ("DN_E", "DN_I_local", "DN_I_NO")


def decode_scalar(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def read_scalar(handle: h5py.File, path: str) -> str | None:
    if path not in handle:
        return None
    return decode_scalar(handle[path][()])


def parse_tfus_identifier(identifier: str, dataset_id: str | None = None) -> dict[str, Any]:
    tokens = identifier.split("_")
    if dataset_id == "dandi-000945-awake-s1-tfus":
        if len(tokens) >= 3 and all(token.isdigit() for token in tokens[1:3]):
            return {
                "condition_type": "tfus",
                "prf_hz": int(tokens[1]),
                "pulse_duration_us": int(tokens[2]),
                "ultrasound_duration_ms": 67,
                "drive_voltage_v": None,
            }
        return {"condition_type": "non_tfus_or_unresolved"}
    if len(tokens) < 5 or not all(token.isdigit() for token in tokens[1:5]):
        return {"condition_type": "non_tfus_or_unresolved"}
    parsed: dict[str, Any] = {
        "condition_type": "tfus",
        "prf_hz": int(tokens[1]),
        "pulse_duration_us": int(tokens[2]),
        "ultrasound_duration_ms": int(tokens[3]),
        "drive_voltage_v": int(tokens[4]),
    }
    if len(tokens) >= 6:
        parsed["target_or_recording_label"] = tokens[5]
    return parsed


def audit_nwb(path: Path, dataset_root: Path, dataset_id: str) -> dict[str, Any]:
    with h5py.File(path, "r") as handle:
        identifier = read_scalar(handle, "identifier") or ""
        unit_columns = sorted(handle["units"].keys()) if "units" in handle else []
        trial_columns = (
            sorted(handle["intervals/trials"].keys())
            if "intervals/trials" in handle
            else []
        )
        labels = []
        if "units/celltype_label" in handle:
            labels = [decode_scalar(value) for value in handle["units/celltype_label"][()]]
        row = {
            "path": str(path.relative_to(dataset_root)),
            "identifier": identifier,
            "subject_id": read_scalar(handle, "general/subject/subject_id"),
            "species": read_scalar(handle, "general/subject/species"),
            "sex": read_scalar(handle, "general/subject/sex"),
            "session_description": read_scalar(handle, "session_description"),
            "session_start_time": read_scalar(handle, "session_start_time"),
            "notes": read_scalar(handle, "general/notes"),
            "stimulus_note": read_scalar(handle, "general/stimulus"),
            "unit_count": len(handle["units/id"]) if "units/id" in handle else 0,
            "spike_count": len(handle["units/spike_times"])
            if "units/spike_times" in handle
            else 0,
            "trial_count": len(handle["intervals/trials/id"])
            if "intervals/trials/id" in handle
            else 0,
            "unit_columns": unit_columns,
            "trial_columns": trial_columns,
            "celltype_label_counts": dict(sorted(Counter(labels).items())),
        }
        row.update(parse_tfus_identifier(identifier, dataset_id))
        return row


def audit_dandi(dataset_id: str, raw_root: Path, manifest_root: Path) -> dict[str, Any]:
    manifest_path = manifest_root / f"{dataset_id}.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dataset_root = raw_root / dataset_id
    files = [
        audit_nwb(path, dataset_root, dataset_id)
        for path in sorted(dataset_root.rglob("*.nwb"))
    ]
    subjects = sorted({row["subject_id"] for row in files if row["subject_id"]})
    identifiers = [row["identifier"] for row in files]
    label_counts: Counter[str] = Counter()
    for row in files:
        label_counts.update(row["celltype_label_counts"])
    notes = Counter(row["notes"] for row in files if row["notes"])
    tfus_rows = [row for row in files if row["condition_type"] == "tfus"]
    return {
        "dataset_id": dataset_id,
        "manifest_path": str(manifest_path),
        "repository_metadata": manifest["metadata"],
        "manifest_file_count": manifest["file_count"],
        "observed_nwb_file_count": len(files),
        "manifest_bytes": manifest["downloaded_size"],
        "subject_count": len(subjects),
        "subjects": subjects,
        "unit_table_rows": sum(row["unit_count"] for row in files),
        "spike_count": sum(row["spike_count"] for row in files),
        "trial_count": sum(row["trial_count"] for row in files),
        "tfus_file_count": len(tfus_rows),
        "non_tfus_or_unresolved_file_count": len(files) - len(tfus_rows),
        "prf_hz": sorted({row["prf_hz"] for row in tfus_rows}),
        "pulse_duration_us": sorted({row["pulse_duration_us"] for row in tfus_rows}),
        "ultrasound_duration_ms": sorted(
            {row["ultrasound_duration_ms"] for row in tfus_rows}
        ),
        "drive_voltage_v": sorted({row["drive_voltage_v"] for row in tfus_rows}),
        "identifier_contains_sham_count": sum(
            "sham" in identifier.lower() for identifier in identifiers
        ),
        "unit_label_value_counts": dict(sorted(label_counts.items())),
        "session_note_counts": dict(sorted(notes.items())),
        "files": files,
    }


def audit_geo(raw_root: Path, manifest_root: Path) -> dict[str, Any]:
    manifest_path = manifest_root / f"{GEO_DATASET}.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_path = raw_root / GEO_DATASET / manifest["files"][0]["path"]
    selected_genes = {name: None for name in ("Kcnn2", "Kcnk10", "Gabra1", "Gabra2", "Piezo1", "Piezo2", "Trpc6")}
    row_count = 0
    with gzip.open(data_path, "rt", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        cell_count = len(header) - 1
        cell_prefixes = Counter(column.split(".", 1)[0] for column in header[1:])
        for row in reader:
            row_count += 1
            gene = row[0]
            if gene not in selected_genes:
                continue
            values = [float(value) for value in row[1:]]
            selected_genes[gene] = {
                "nonzero_cells": sum(value > 0 for value in values),
                "nonzero_fraction": sum(value > 0 for value in values) / len(values),
                "mean_expression": sum(values) / len(values),
                "max_expression": max(values),
            }
    return {
        "dataset_id": GEO_DATASET,
        "manifest_path": str(manifest_path),
        "repository_metadata": manifest["metadata"],
        "data_path": str(data_path),
        "cell_count": cell_count,
        "gene_row_count": row_count,
        "cell_annotation_prefix_counts": dict(sorted(cell_prefixes.items())),
        "selected_gene_expression": selected_genes,
    }


def evidence_transfer_matrix() -> list[dict[str, Any]]:
    return [
        {
            "dataset_id": "dandi-000173-tfus-s1",
            "evidence_tier": "Tier-C",
            "permitted_uses": [
                "cortical in-vivo spike-response analysis pipeline",
                "long-timescale pre/post tFUS plasticity prior",
                "sham/off-target sensitivity analysis after label resolution",
            ],
            "blocked_uses": [
                "direct DN calibration",
                "DN subtype response fitting",
                "direct-only versus sensory-only decomposition",
            ],
            "limitation": "S1 rather than DN; local identifiers all contain sham and do not resolve the repository description's true/sham conditions.",
            "formal_parameter_transfer": False,
        },
        {
            "dataset_id": "dandi-000955-tfus-camkii-s1",
            "evidence_tier": "Tier-C",
            "permitted_uses": [
                "PRF and pulse-duration response-shape prior",
                "awake cortical tFUS spike-analysis pipeline",
                "hypothesis generation for cell-selective ultrasound effects",
            ],
            "blocked_uses": [
                "DN subtype response fitting",
                "per-unit CaMKII/PV calibration",
                "formal mechanism acceptance",
            ],
            "limitation": "One S1 animal; downloaded NWB unit tables contain no per-unit subtype column or optotag classification.",
            "formal_parameter_transfer": False,
        },
        {
            "dataset_id": "dandi-001200-tfus-camkii-pv-s1-pom",
            "evidence_tier": "Tier-C",
            "permitted_uses": [
                "S1-versus-POm regional response prior",
                "PRF, pulse-duration, and drive-voltage response-shape prior",
                "session-level CaMKII/PV viral-condition sensitivity analysis",
            ],
            "blocked_uses": [
                "per-unit excitatory/inhibitory subtype fitting",
                "DN_E, DN_I_local, or DN_I_NO calibration",
                "formal mechanism acceptance",
            ],
            "limitation": "Two animals outside DN; celltype_label contains recording-region labels and viral identity is session-level metadata, not a per-unit functional subtype label.",
            "formal_parameter_transfer": False,
        },
        {
            "dataset_id": GEO_DATASET,
            "evidence_tier": "Tier-B-prior",
            "permitted_uses": [
                "mouse excitatory cerebellar-nuclei channel-expression prior",
                "ranking K/AHP and GABA-related candidate mechanisms",
            ],
            "blocked_uses": [
                "ultrasound response fitting",
                "inhibitory DN subtype parameterization",
                "causal mechanism acceptance",
            ],
            "limitation": "Transcript counts are not functional ultrasound responses and cover a VGLUT2-related mouse population.",
            "formal_parameter_transfer": False,
        },
        {
            "dataset_id": "dandi-000945-awake-s1-tfus",
            "evidence_tier": "Tier-C",
            "permitted_uses": [
                "awake S1 RSU-versus-FSU response-shape prior",
                "animal-level PRF sensitivity analysis",
                "artifact and anesthesia sensitivity analysis",
            ],
            "blocked_uses": [
                "RSU/FSU to DN subtype identity transfer",
                "absolute current transfer into DN",
                "formal mechanism acceptance",
            ],
            "limitation": "Ten S1 animals with putative waveform classes, not dentate-nucleus cell identities.",
            "formal_parameter_transfer": False,
        },
        {
            "dataset_id": "dandi-001199-s1-pom-tfus",
            "evidence_tier": "Tier-C",
            "permitted_uses": [
                "S1/POm pathway and target-location response prior",
                "PRF, pulse-duration and drive-voltage sensitivity analysis",
                "sham/control pipeline development where labels resolve",
            ],
            "blocked_uses": [
                "DN subtype response fitting",
                "unknown label coercion to RSU/FSU",
                "formal mechanism acceptance",
            ],
            "limitation": "Thirteen non-DN animals; local celltype labels are predominantly unknown or region labels.",
            "formal_parameter_transfer": False,
        },
    ]


def source_registry(audits: dict[str, Any]) -> dict[str, Any]:
    downloaded = []
    for dataset_id in (*DANDI_DATASETS, GEO_DATASET):
        audit = audits[dataset_id]
        metadata = audit["repository_metadata"]
        downloaded.append(
            {
                "dataset_id": dataset_id,
                "repository": metadata["repository"],
                "identifier": metadata["identifier"],
                "version": metadata.get("version"),
                "doi": metadata.get("doi"),
                "license": metadata["license"],
                "access_status": "downloaded_hash_verified",
                "manifest_path": audit["manifest_path"],
                "formal_dn_tus_evidence": False,
            }
        )
    unavailable = [
        {
            "dataset_id": "dryad-rat-dcn-synchrony",
            "repository": "Dryad",
            "identifier": "10.5061/dryad.61pt552",
            "license": "CC0",
            "access_status": "metadata_verified_download_http_401_or_403",
            "formal_dn_tus_evidence": False,
        },
        {
            "dataset_id": "dryad-obus",
            "repository": "Dryad",
            "identifier": "10.5061/dryad.zgmsbccr0",
            "license": "CC0",
            "access_status": "metadata_verified_download_http_401_or_403",
            "formal_dn_tus_evidence": False,
        },
        {
            "dataset_id": "dryad-macaque-dentate",
            "repository": "Dryad",
            "identifier": "10.5061/dryad.1rn8pk14s",
            "license": "CC0",
            "access_status": "metadata_verified_download_http_401_or_403",
            "formal_dn_tus_evidence": False,
        },
        {
            "dataset_id": "osf-auditory-confound",
            "repository": "OSF",
            "identifier": "4qsed",
            "license": "publication_declares_public; live license not captured",
            "access_status": "publication_link_verified_api_http_401",
            "formal_dn_tus_evidence": False,
        },
    ]
    sample_manifest = Path(
        "research/open_data_v3/manifests/dandi-000946-small-waveform-audit.json"
    )
    if sample_manifest.is_file():
        sample = json.loads(sample_manifest.read_text(encoding="utf-8"))
        downloaded.append(
            {
                "dataset_id": sample["dataset_id"],
                "repository": "DANDI",
                "identifier": "DANDI:000946",
                "version": sample["metadata"]["version"],
                "doi": None,
                "license": "spdx:CC-BY-4.0",
                "access_status": "selective_audit_sample_downloaded_hash_verified",
                "manifest_path": str(sample_manifest.resolve()),
                "selection_rule": sample["metadata"]["selection_rule"],
                "formal_dn_tus_evidence": False,
            }
        )
    return {
        "schema_version": 1,
        "generated_date": "2026-07-28",
        "downloaded_sources": downloaded,
        "unavailable_sources": unavailable,
        "formal_dn_subtype_ultrasound_counts": {subtype: 0 for subtype in DN_SUBTYPES},
        "candidate_promotion_allowed": False,
    }


def render_report(audits: dict[str, Any], matrix: list[dict[str, Any]]) -> str:
    d173 = audits["dandi-000173-tfus-s1"]
    d955 = audits["dandi-000955-tfus-camkii-s1"]
    d1200 = audits["dandi-001200-tfus-camkii-pv-s1-pom"]
    d945 = audits["dandi-000945-awake-s1-tfus"]
    d1199 = audits["dandi-001199-s1-pom-tfus"]
    geo = audits[GEO_DATASET]
    gene_lines = []
    for gene, values in geo["selected_gene_expression"].items():
        if values is None:
            gene_lines.append(f"- `{gene}`：数据表中未找到。")
        else:
            gene_lines.append(
                f"- `{gene}`：{values['nonzero_cells']}/{geo['cell_count']} 个细胞非零，"
                f"非零比例 {values['nonzero_fraction']:.1%}。"
            )
    matrix_lines = []
    for row in matrix:
        matrix_lines.append(
            f"| `{row['dataset_id']}` | {row['evidence_tier']} | "
            f"{'；'.join(row['permitted_uses'])} | 否 |"
        )
    return "\n".join(
        [
            "# DN-TUS 开源数据审计",
            "",
            "日期：2026-07-28",
            "",
            "## 结论",
            "",
            "- 当前开源数据可增强跨脑区 tFUS 参数先验、分析流程和候选机制排序。",
            "- 当前仍没有可分别校准 `DN_E`、`DN_I_local`、`DN_I_NO` 的直接 DN 超声数据。",
            "- 三类 DN 的 formal Tier-A 计数均保持为 0，candidate 晋级继续阻塞。",
            "- 任何 S1、POm 或转录组参数都不得直接写入 formal DN response surface。",
            "",
            "## 已下载并校验",
            "",
            f"- DANDI 000173：{d173['observed_nwb_file_count']} 个 NWB，{d173['subject_count']} 只动物，"
            f"{d173['unit_table_rows']} 个 unit-table 行，{d173['spike_count']} 个 spike。"
            f"{d173['identifier_contains_sham_count']} 个文件 identifier 含 `sham`，真实/假刺激标签仍未解析。",
            f"- DANDI 000955：{d955['observed_nwb_file_count']} 个 NWB，{d955['subject_count']} 只动物，"
            f"{d955['unit_table_rows']} 个 unit-table 行，{d955['spike_count']} 个 spike。"
            "NWB unit 表没有每单元 CaMKII/PV 或 optotag 分类字段。",
            f"- DANDI 001200：{d1200['observed_nwb_file_count']} 个 NWB，{d1200['subject_count']} 只动物，"
            f"{d1200['unit_table_rows']} 个 unit-table 行，{d1200['spike_count']} 个 spike。"
            "`celltype_label` 的实际取值为 S1/POm；病毒类型只存在于 session 注释。",
            f"- GEO GSE184385：{geo['cell_count']} 个 VGLUT2-related 细胞，{geo['gene_row_count']} 个基因行。",
            f"- DANDI 000945：{d945['observed_nwb_file_count']} 个 NWB，{d945['subject_count']} 只动物，"
            f"{d945['unit_table_rows']} 个 unit-table 行；包含 RSU/FSU 波形分类标签。",
            f"- DANDI 001199：{d1199['observed_nwb_file_count']} 个 NWB，{d1199['subject_count']} 只动物，"
            f"{d1199['unit_table_rows']} 个 unit-table 行；标签主要为未知值或脑区。",
            "",
            "## 标识符与元数据审计",
            "",
            f"- DANDI 000955 实际 PRF：{d955['prf_hz']} Hz；pulse duration：{d955['pulse_duration_us']} μs；"
            f"duration：{d955['ultrasound_duration_ms']} ms；drive voltage：{d955['drive_voltage_v']} V。",
            "- DANDI 000955 描述写有 400 μs，但本地 identifier 实际出现 600 μs；模型应以逐文件 identifier 为准并记录此差异。",
            f"- DANDI 001200 实际 tFUS PRF：{d1200['prf_hz']} Hz；pulse duration：{d1200['pulse_duration_us']} μs；"
            f"duration：{d1200['ultrasound_duration_ms']} ms；drive voltage：{d1200['drive_voltage_v']} V。",
            f"- DANDI 001200 包含 {d1200['tfus_file_count']} 个可按 identifier 解析的 tFUS 文件，"
            f"以及 {d1200['non_tfus_or_unresolved_file_count']} 个 optogenetic/未解析文件。",
            "",
            "## 转录组候选机制先验",
            "",
            *gene_lines,
            "",
            "这些表达结果只用于候选机制排序；不证明通道介导超声响应，也不提供抑制性 DN 亚型参数。",
            "",
            "## 证据转移矩阵",
            "",
            "| 数据集 | 层级 | 允许用途 | formal 参数转移 |",
            "|---|---|---|---|",
            *matrix_lines,
            "",
            "## 必须保持的阻塞",
            "",
            "- `DN_E` direct-ultrasound Tier-A：0。",
            "- `DN_I_local` direct-ultrasound Tier-A：0。",
            "- `DN_I_NO` direct-ultrasound Tier-A：0。",
            "- 无 DN-focus/off-focus/sensory 配对数据。",
            "- 无 DN 机制阻断实验。",
            "- 无正常动物与 SCA 动物的预注册配对验证。",
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", type=Path, default=Path("research/open_data_v3/raw"))
    parser.add_argument(
        "--manifest-root", type=Path, default=Path("research/open_data_v3/manifests")
    )
    parser.add_argument(
        "--output-root", type=Path, default=Path("research/open_data_v3/audits")
    )
    args = parser.parse_args()
    raw_root = args.raw_root.resolve()
    manifest_root = args.manifest_root.resolve()
    output_root = args.output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    audits = {
        dataset_id: audit_dandi(dataset_id, raw_root, manifest_root)
        for dataset_id in DANDI_DATASETS
    }
    audits[GEO_DATASET] = audit_geo(raw_root, manifest_root)
    matrix = evidence_transfer_matrix()
    combined = {
        "schema_version": 1,
        "generated_date": "2026-07-28",
        "datasets": audits,
        "formal_readiness": {
            "dn_subtype_direct_ultrasound_counts": {
                subtype: 0 for subtype in DN_SUBTYPES
            },
            "candidate_promotion_allowed": False,
            "blockers": [
                "no direct DN_E ultrasound dataset",
                "no direct DN_I_local ultrasound dataset",
                "no direct DN_I_NO ultrasound dataset",
                "no DN sensory/off-focus control matrix",
            ],
        },
    }
    (output_root / "dn_tus_open_data_audit.json").write_text(
        json.dumps(combined, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output_root / "evidence_transfer_matrix.json").write_text(
        json.dumps(matrix, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output_root / "dn_tus_open_data_audit.md").write_text(
        render_report(audits, matrix), encoding="utf-8"
    )
    registry = source_registry(audits)
    (manifest_root / "source_registry.json").write_text(
        json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": "completed",
                "audited_datasets": list(audits),
                "formal_dn_tier_a_counts": {subtype: 0 for subtype in DN_SUBTYPES},
                "candidate_promotion_allowed": False,
                "output_root": str(output_root),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
