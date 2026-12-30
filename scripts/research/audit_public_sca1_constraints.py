"""Audit public SCA1 transcriptomic evidence without activating a disease profile.

The public packages in research/open_data_v24-v31 contain useful disease-state
priors, but they are not electrophysiology, ultrasound, or projection-defined
subtype measurements.  This script creates an explicit boundary receipt that
can be consumed by later data-intake work without converting expression ratios
into conductances or synthetic treatment effects.
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FILES = {
    "whole_cerebellum": ROOT / "research/open_data_v24_sca1_disease_state/derived/sca1_disease_state_evidence.json",
    "dcn_cell_resolved": ROOT / "research/open_data_v25_sca1_cell_resolved/derived/sca1_dcn_cell_resolved_access_evidence.json",
    "dcn_pseudobulk": ROOT / "research/open_data_v28_sca1_dcn_animal_pseudobulk/derived/sca1_dcn_animal_pseudobulk_evidence.json",
    "metadata_correction": ROOT / "research/open_data_v30_sca1_metadata_correction/derived/sca1_metadata_correction_evidence.json",
    "coarse_identity": ROOT / "research/open_data_v31_sca1_dcn_coarse_identity/derived/sca1_dcn_coarse_identity_evidence.json",
}
TREND_CSV = ROOT / "research/open_data_v28_sca1_dcn_animal_pseudobulk/derived/sca1_dcn_animal_pseudobulk_effects.csv"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"evidence is not an object: {path}")
    return value


def build(output: Path, files: dict[str, Path] | None = None) -> dict:
    files = DEFAULT_FILES if files is None else files
    evidence = {name: _read(path) for name, path in files.items()}

    whole = evidence["whole_cerebellum"]
    cell = evidence["dcn_cell_resolved"]
    pseudo = evidence["dcn_pseudobulk"]
    correction = evidence["metadata_correction"]
    identity = evidence["coarse_identity"]

    if whole.get("source", {}).get("accession") != "GSE211678":
        raise ValueError("unexpected whole-cerebellum accession")
    if cell.get("source", {}).get("accession") != "GSE246183":
        raise ValueError("unexpected DCN accession")
    if pseudo.get("source", {}).get("accession") != "GSE246183":
        raise ValueError("pseudobulk accession mismatch")
    ages = cell.get("source", {}).get("mouse_ages_weeks")
    if ages != [5, 12, 18, 24, 30]:
        raise ValueError("unexpected public age grid")

    forbidden = {
        "functional_current_change_identified": False,
        "direct_dn_ultrasound_response_identified": False,
        "absolute_conductance_fit_allowed": False,
        "ultrasound_parameter_fit_allowed": False,
        "state_dependent_tus_mechanism_matrix_allowed": False,
        "sca_tus_efficacy_testing_allowed": False,
        "direct_dn_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    decisions = []
    for name, obj in evidence.items():
        for section_name in ("mechanism_decision", "formal_boundary"):
            section = obj.get(section_name, {})
            if not isinstance(section, dict):
                continue
            for key, expected in forbidden.items():
                if key in section and section[key] is not expected:
                    raise ValueError(f"{name}.{section_name}.{key} violates boundary")
        decisions.append({
            "name": name,
            "status": obj.get("status"),
            "source_accession": obj.get("source", {}).get("accession"),
        })

    # This is a source constraint, not a model run.  The manifest is read only
    # to make accidental promotion of SCA1 into the active scaffold impossible.
    manifest_path = ROOT / "src/dn_sca_tus/full_network/manifest_v2.json"
    manifest = _read(manifest_path)
    if manifest.get("disease_profile") != "SCA_unspecified":
        raise ValueError("active manifest disease profile was promoted")
    conditions = {row["name"]: row for row in manifest.get("conditions", [])}
    if conditions.get("D_sham", {}).get("disease_profile") != "SCA_unspecified":
        raise ValueError("D_sham is not neutral")
    if conditions.get("D_TUS", {}).get("disease_profile") != "SCA_unspecified":
        raise ValueError("D_TUS is not neutral")

    output.mkdir(parents=True, exist_ok=True)
    trend_rows = []
    with TREND_CSV.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if (row.get("metadata_mapping") == "h5"
                    and row.get("low_nucleus_exclusion") == "False"
                    and row.get("large_robust_trend") == "True"):
                trend_rows.append(row)
    if len(trend_rows) != 42:
        raise ValueError(f"unexpected prespecified trend count: {len(trend_rows)}")
    trend_directions = defaultdict(set)
    for row in trend_rows:
        trend_directions[row["gene"]].add(row["direction"])
    reversal_genes = sorted(gene for gene, directions in trend_directions.items() if len(directions) > 1)
    trend_fields = [
        "gene", "timepoint", "wt_animal_count", "sca1_animal_count",
        "effect_sca1_minus_wt_log2", "direction", "exact_permutation_p",
        "leave_one_out_direction_robust", "large_robust_trend", "bh_q",
    ]
    with (output / "sca1_public_trend_index.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=trend_fields)
        writer.writeheader()
        writer.writerows({field: row[field] for field in trend_fields} for row in trend_rows)
    source_records = []
    for name, path in files.items():
        source_records.append({
            "name": name,
            "path": path.relative_to(ROOT).as_posix(),
            "sha256": _sha(path),
            "bytes": path.stat().st_size,
        })
    receipt = {
        "schema": "public-sca1-constraint-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_label": "public-neighbor",
        "biological_validation": False,
        "model_animal_count": 0,
        "network_runs": 0,
        "real_samples_in_model": 0,
        "active_disease_profile": manifest["disease_profile"],
        "source_records": source_records,
        "trend_index": {
            "path": "sca1_public_trend_index.csv",
            "source_path": TREND_CSV.relative_to(ROOT).as_posix(),
            "source_sha256": _sha(TREND_CSV),
            "selection_rule": "metadata_mapping=h5, low_nucleus_exclusion=False, large_robust_trend=True",
            "row_count": len(trend_rows),
            "gene_count": len(trend_directions),
            "direction_reversal_genes": reversal_genes,
            "interpretation": "prespecified age-stratified expression trends only; not a functional parameter table",
        },
        "public_datasets": {
            "whole_cerebellum_GSE211678": {
                "age": "12 weeks",
                "replicates": whole.get("source", {}).get("biological_replicates"),
                "dn_cn_resolved": whole.get("source", {}).get("dn_cn_resolved"),
                "ultrasound_recording": whole.get("source", {}).get("ultrasound_recording"),
            },
            "dcn_GSE246183": {
                "age_grid_weeks": ages,
                "animal_count": cell.get("source", {}).get("mouse_sample_count"),
                "dn_cn_resolved": cell.get("source", {}).get("dn_cn_resolved"),
                "ultrasound_recording": cell.get("source", {}).get("ultrasound_recording"),
                "metadata_conflict_batches": pseudo.get("quality_audit", {}).get("metadata_genotype_conflict_batches"),
            },
        },
        "decisions": decisions,
        "allowed_use": [
            "retain age-stratified transcriptomic direction as a public disease-state prior",
            "use corrected h5ad animal mapping for later descriptive sensitivity analysis",
            "prepare a blocked subtype dossier with explicit source hashes",
        ],
        "blocked_use": [
            "do not convert expression fold changes into conductance or synaptic weight changes",
            "do not identify projection-defined DN_E, DN_I_local, or DN_I_NO from coarse DCN labels",
            "do not infer direct DN ultrasound response or treatment efficacy",
            "do not activate SCA1 in the current scaffold before age-matched electrophysiology and subtype confirmation",
        ],
        "age_gap_note": "The public grid ends at 30 weeks and is not an 8-month LCN electrophysiology cohort.",
    }
    path = output / "receipt.json"
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = [
        "# Public SCA1 constraint audit",
        "",
        "This audit links the locked public SCA1 packages to the current reduced scaffold without activating a disease profile.",
        "",
        "## Admitted evidence",
        "",
        "- GSE211678 provides whole-cerebellum expression at 12 weeks with three biological replicates per condition.",
        "- GSE246183 provides DCN-resolved transcript counts across 5, 12, 18, 24 and 30 weeks with animal-level pseudobulk available.",
        "- The GSE246183 h5ad mapping has two corrected metadata batches, while Table S1 count columns remain unreliable for composition claims.",
        "- The audit exports 42 prespecified h5ad-mapped, leave-one-out direction-robust trend rows to `sca1_public_trend_index.csv`; these rows remain expression trends rather than conductance parameters.",
        f"- Six genes reverse direction across the selected age-stratified trend rows ({', '.join(reversal_genes)}), so a single age-independent disease parameter would be unjustified.",
        "",
        "## Boundary",
        "",
        "The data constrain disease-state expression directions only. They do not identify projection-defined DN subtypes, functional currents, direct ultrasound responses or treatment efficacy. The active manifest remains `SCA_unspecified` and no model run or animal sample is claimed.",
        "",
        "## Decision",
        "",
        "Retain these packages as public-neighbor priors and intake templates. Keep disease parameterization blocked until age-matched, identity-resolved electrophysiology and independent animal-level validation are available.",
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
                      "active_disease_profile": result["active_disease_profile"],
                      "source_count": len(result["source_records"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
