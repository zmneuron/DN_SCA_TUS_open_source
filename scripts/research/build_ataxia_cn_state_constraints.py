#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v9_ataxia_cn_signatures"
RAW_ROOT = PACK_ROOT / "raw/source_data"
METADATA_ROOT = PACK_ROOT / "metadata"
OUTPUT_ROOT = PACK_ROOT / "derived"

ANIMAL_METRICS = ("Firing Rate", "CV2", "Skewness", "ISI_25", "ISI_100", "IBP", "RI")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def number(value: Any) -> float | None:
    if pd.isna(value):
        return None
    return float(value)


def build_constraints() -> dict[str, Any]:
    figure1_path = RAW_ROOT / "elife-91483-fig1-data1.xlsx"
    figure2_path = RAW_ROOT / "elife-91483-fig2-data1.xlsx"
    supplementary_zip = PACK_ROOT / "raw/PMC11286262_supplementary.zip"
    fulltext_path = METADATA_ROOT / "fulltext.xml"
    search_path = METADATA_ROOT / "europepmc_search.json"
    paths = (figure1_path, figure2_path, supplementary_zip, fulltext_path, search_path)
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    figure1 = pd.read_excel(figure1_path)
    required_columns = {"MouseID", "Group", *ANIMAL_METRICS}
    if not required_columns.issubset(figure1.columns):
        raise ValueError("Figure 1 source data missing required columns")
    animal = figure1.groupby(["Group", "MouseID"], as_index=False)[list(ANIMAL_METRICS)].median()
    animal.to_csv(OUTPUT_ROOT / "ataxia_cn_animal_level_metrics.csv", index=False)

    comparisons = []
    for metric in ANIMAL_METRICS:
        ataxia = animal.loc[animal["Group"] == "Ataxia", metric].dropna().to_numpy(dtype=float)
        control = animal.loc[animal["Group"] == "Control", metric].dropna().to_numpy(dtype=float)
        test = mannwhitneyu(ataxia, control, alternative="two-sided", method="auto")
        comparisons.append(
            {
                "metric": metric,
                "ataxia_animal_count": int(len(ataxia)),
                "control_animal_count": int(len(control)),
                "ataxia_median": float(np.median(ataxia)),
                "control_median": float(np.median(control)),
                "median_delta": float(np.median(ataxia) - np.median(control)),
                "mann_whitney_u": float(test.statistic),
                "p_value_descriptive": float(test.pvalue),
            }
        )
    pd.DataFrame(comparisons).to_csv(OUTPUT_ROOT / "ataxia_cn_animal_level_comparison.csv", index=False)

    figure2 = pd.read_excel(figure2_path)
    if not {"Group", "Skewness", "CV2", "ISI_25"}.issubset(figure2.columns):
        raise ValueError("Figure 2 source data missing required columns")
    sca1_rows = []
    for group, frame in figure2.groupby("Group"):
        sca1_rows.append(
            {
                "group": str(group),
                "cell_count": int(len(frame)),
                "animal_count": None,
                "skewness_median": number(frame["Skewness"].median()),
                "cv2_median": number(frame["CV2"].median()),
                "isi_25_median": number(frame["ISI_25"].median()),
                "inferential_use_allowed": False,
            }
        )
    pd.DataFrame(sca1_rows).to_csv(OUTPUT_ROOT / "sca1_cn_cell_level_descriptive.csv", index=False)

    comparison_map = {row["metric"]: row for row in comparisons}
    sca1_map = {row["group"]: row for row in sca1_rows}
    return {
        "schema_version": 1,
        "generated_date": "2026-07-30",
        "dataset_id": "elife-91483-cerebellar-nuclei-disease-signatures-v1",
        "source_doi": "10.7554/eLife.91483",
        "source_pmid": "39072369",
        "source_pmcid": "PMC11286262",
        "license": "CC-BY-4.0",
        "evidence_status": "real_awake_cerebellar_nuclei_disease_source_data",
        "statistical_unit_policy": "animal for Figure 1 inference; Figure 2 SCA1 values are cell-level descriptive only because MouseID is absent",
        "figure1": {
            "cell_count": int(len(figure1)),
            "animal_count": int(figure1["MouseID"].nunique()),
            "group_counts": {
                group: {
                    "cells": int(len(frame)),
                    "animals": int(frame["MouseID"].nunique()),
                }
                for group, frame in figure1.groupby("Group")
            },
            "ataxia_vs_control_animal_level": comparison_map,
            "ataxia_signature": {
                "firing_rate": "not significantly separated at animal level in this small cohort",
                "cv2": "lower; abnormally regular firing",
                "skewness": "lower",
                "rhythmicity_index": "higher",
                "interpretation": "Nondegenerative ataxia cannot be represented by DN firing-rate elevation alone.",
            },
        },
        "figure2_sca1": {
            "groups": sca1_map,
            "sca1_isi_25_median": sca1_map["Sca1"]["isi_25_median"],
            "control_isi_25_median": sca1_map["Control"]["isi_25_median"],
            "direction": "SCA1 cells show substantially more long interspike intervals/pause-prone firing than control in the source-data table.",
            "animal_level_inference_allowed": False,
        },
        "state_constraints": [
            "SCA/ataxia states must be stratified by spike signature rather than a single DN mean-rate abnormality.",
            "A nondegenerative ataxia state should represent excessive regularity/rhythmicity even when mean rate is not reliably different.",
            "An SCA1-like neurodegenerative state should represent pause-prone or slow-modulated firing; cell-level source data cannot define animal-level effect size.",
            "Therapeutic normalization must reduce multivariate distance in rate, CV2, skewness, pause and rhythmicity dimensions.",
        ],
        "allowed_uses": [
            "Define qualitative and animal-level trend targets for cerebellar-nuclei disease-state validation.",
            "Reject SCA efficacy claims based only on average DN firing rate.",
            "Select enhancement, suppression or biphasic testing according to baseline spike signature.",
        ],
        "forbidden_uses": [
            "Fit ultrasound mechanism amplitudes from non-ultrasound disease data.",
            "Treat all SCA models as DN hyperactivity.",
            "Use Figure 2 cell rows as independent animals.",
            "Claim behavioral efficacy without ultrasound-treated disease animals.",
            "Promote a formal DN-TUS candidate.",
        ],
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in paths},
    }


def main() -> int:
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    payload = build_constraints()
    output = OUTPUT_ROOT / "ataxia_cn_state_constraints.json"
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "status": payload["evidence_status"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
