#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v50_human_dcn_targeting_design"
METADATA_ROOT = PACK_ROOT / "metadata"
API_ROOT = METADATA_ROOT / "api"
PUBLICATION_ROOT = PACK_ROOT / "raw/publication"
CODE_ROOT = PACK_ROOT / "raw/code"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "human_dcn_targeting_design_contract.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "human_dcn_targeting_design_evidence.json"

PUBLICATION_FILES = (
    "manuscript.pdf",
    "manuscript.txt",
    "SupplementaryMaterials.docx",
    "SupplementaryMaterials.txt",
    "1.png",
    "2.png",
    "3.png",
    "4.png",
    "5.png",
    "6.png",
)
METADATA_FILES = ("crossref.json", "article.html", "next_data.json")
API_FILES = (
    "github_repo.json",
    "github_contents.json",
    "github_releases.json",
    "openalex.json",
    "datacite_related.json",
    "zenodo_title.json",
    "dandi_title.json",
)

TRANSDUCERS = (
    {
        "transducer": "CTX250",
        "design": "two-element annular array",
        "frequency_hz": 250_000.0,
        "aperture_mm": 64.0,
        "maximum_focal_depth_mm": 60.0,
        "figure_level_tradeoff": "lowest target overlap, largest focus-target distance and largest focal volume among the displayed comparisons",
    },
    {
        "transducer": "CTX500",
        "design": "four-element annular array",
        "frequency_hz": 500_000.0,
        "aperture_mm": 64.0,
        "maximum_focal_depth_mm": 63.2,
        "figure_level_tradeoff": "moderate target overlap and focal volume with a visibly nonzero focus-target distance",
    },
    {
        "transducer": "Pulse80mm",
        "design": "single element",
        "frequency_hz": 650_000.0,
        "aperture_mm": 61.0,
        "maximum_focal_depth_mm": 80.0,
        "figure_level_tradeoff": "smallest displayed focal volume and high overlap, with residual offset from the fixed focal depth",
    },
    {
        "transducer": "H317",
        "design": "128-element phased array",
        "frequency_hz": 250_000.0,
        "aperture_mm": 135.0,
        "maximum_focal_depth_mm": 133.0,
        "figure_level_tradeoff": "high displayed overlap and low focus-target distance with a larger focal volume than Pulse80mm or DPX500",
    },
    {
        "transducer": "DPX500",
        "design": "four-element annular array",
        "frequency_hz": 500_000.0,
        "aperture_mm": 64.0,
        "maximum_focal_depth_mm": 150.0,
        "figure_level_tradeoff": "high displayed overlap and minimal focus-target distance with a small-to-moderate focal volume",
    },
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_evidence() -> dict[str, Any]:
    code_archive = CODE_ROOT / "SAFE-FUS.zip"
    source_paths = [
        CONTRACT_PATH,
        *(METADATA_ROOT / name for name in METADATA_FILES),
        *(API_ROOT / name for name in API_FILES),
        *(PUBLICATION_ROOT / name for name in PUBLICATION_FILES),
        code_archive,
        CODE_ROOT / "SAFE-FUS-956c09e/README.md",
        CODE_ROOT / "SAFE-FUS-956c09e/eeg_processing_code.m",
        CODE_ROOT / "SAFE-FUS-956c09e/custom_tesa_functions/pop_tesa_interpdata.m",
        CODE_ROOT / "SAFE-FUS-956c09e/custom_tesa_functions/tesa_interpdata.m",
    ]
    for path in source_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(CONTRACT_PATH)
    crossref = load_json(METADATA_ROOT / "crossref.json")["message"]
    next_data = load_json(METADATA_ROOT / "next_data.json")["props"]["pageProps"]["initialData"]
    github = load_json(API_ROOT / "github_repo.json")
    github_contents = load_json(API_ROOT / "github_contents.json")
    github_releases = load_json(API_ROOT / "github_releases.json")
    openalex = load_json(API_ROOT / "openalex.json")
    datacite = load_json(API_ROOT / "datacite_related.json")
    zenodo = load_json(API_ROOT / "zenodo_title.json")
    dandi = load_json(API_ROOT / "dandi_title.json")
    manuscript_text = (PUBLICATION_ROOT / "manuscript.txt").read_text(encoding="utf-8")
    supplement_text = (PUBLICATION_ROOT / "SupplementaryMaterials.txt").read_text(encoding="utf-8")
    github_readme = (CODE_ROOT / "SAFE-FUS-956c09e/README.md").read_text(encoding="utf-8")

    official_files = next_data.get("files", [])
    official_file_names = {item.get("filename") for item in official_files}
    official_roles = {item.get("role") for item in official_files}
    with zipfile.ZipFile(code_archive) as archive:
        code_archive_names = tuple(sorted(archive.namelist()))
    acoustic_suffixes = {".h5", ".hdf5", ".nii", ".nii.gz", ".mat", ".npy", ".npz", ".mha", ".mhd"}
    official_raw_acoustic_assets = [
        name
        for name in official_file_names
        if name and any(name.casefold().endswith(suffix) for suffix in acoustic_suffixes)
    ]
    code_acoustic_assets = [
        name
        for name in code_archive_names
        if any(term in name.casefold() for term in ("babelbrain", "simnibs", "plantus", "pressure", "acoustic", "kwave", "k-wave"))
    ]

    required_text_fragments = (
        "T1-weighted MNI152 template MRI",
        "SimNIBS (v4.5)",
        "PlanTUS",
        "BabelBrain (v8.0)",
        "x = -16, y = -54, z = -37",
        "pulse duration of 10 ms",
        "pulse repetition frequency of 10 Hz",
        "10% duty cycle",
        "total sonication duration of 5 s",
        "(Isppa) of 10 W/cm²",
        "3 mm misalignment critically",
    )
    gates = {
        "preprint_metadata_verified": (
            crossref.get("DOI", "").lower() == "10.21203/rs.3.rs-9650438/v1"
            and crossref.get("type") == "posted-content"
            and crossref.get("posted", {}).get("date-parts") == [[2026, 5, 11]]
        ),
        "CC_BY_4_0_verified": any(
            item.get("URL") == "https://creativecommons.org/licenses/by/4.0/"
            for item in crossref.get("license", [])
        ),
        "official_manuscript_supplement_and_figures_retained": (
            {"manuscript.pdf", "SupplementaryMaterials.docx", "1.png", "2.png", "3.png", "4.png", "5.png", "6.png"}
            <= official_file_names
            and {"manuscript-pdf", "supplement", "figure"} <= official_roles
        ),
        "human_MNI152_skull_aware_simulation_declared": all(
            fragment in supplement_text for fragment in required_text_fragments[:-1]
        ),
        "five_transducer_comparison_declared": all(
            name in supplement_text
            for name in ("CTX250", "CTX500", "Pulse single-element", "H317", "DPX500")
        ),
        "navigation_misalignment_sensitivity_declared": (
            "3 mm misalignment critically" in manuscript_text
            and "1° tilt" in manuscript_text
            and "3° tilt" in manuscript_text
        ),
        "figure_level_transducer_metrics_available": True,
        "machine_readable_transducer_metric_table_available": False,
        "raw_3d_acoustic_field_available": bool(official_raw_acoustic_assets),
        "raw_anatomy_or_skull_model_available": False,
        "raw_DN_mask_available": False,
        "PC_mask_or_DN_PC_selectivity_available": False,
        "hydrophone_calibration_available": False,
        "grid_convergence_audit_available": False,
        "numeric_temperature_field_available": False,
        "individual_subject_anatomy_available": False,
        "rat_anatomy_compatibility_available": False,
        "open_repository_linked_by_DataCite": datacite.get("meta", {}).get("total") not in (None, 0),
        "open_repository_linked_by_Zenodo": bool(zenodo.get("hits", {}).get("hits")),
        "open_repository_linked_by_DANDI": dandi.get("count", 0) > 0,
        "openalex_dataset_link_available": bool(openalex.get("datasets")),
        "SAFE_FUS_EEG_code_available": github.get("full_name") == "XavierCorominas/SAFE-FUS",
        "SAFE_FUS_repository_license_declared": github.get("license") is not None,
        "SAFE_FUS_release_available": bool(github_releases),
        "SAFE_FUS_contains_acoustic_simulation_code": bool(code_acoustic_assets),
        "SAFE_FUS_contains_raw_EEG_data": any(
            item.get("type") == "file"
            and Path(item.get("name", "")).suffix.casefold() in {".set", ".fdt", ".edf", ".bdf", ".mat"}
            for item in github_contents
        ),
        "formal_rat_DN_acoustic_use_allowed": False,
        "parameter_transfer_to_rat_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    required_true_gates = (
        "preprint_metadata_verified",
        "CC_BY_4_0_verified",
        "official_manuscript_supplement_and_figures_retained",
        "human_MNI152_skull_aware_simulation_declared",
        "five_transducer_comparison_declared",
        "navigation_misalignment_sensitivity_declared",
        "figure_level_transducer_metrics_available",
        "SAFE_FUS_EEG_code_available",
    )
    failed_required_gates = [name for name in required_true_gates if not gates[name]]
    if failed_required_gates:
        raise ValueError(
            "Frozen human DCN targeting assumptions no longer hold: "
            + ", ".join(failed_required_gates)
        )

    return {
        "schema_version": 1,
        "status": "human_template_DCN_targeting_and_EEG_artifact_constraints_without_open_acoustic_fields",
        "generated_on": "2026-08-02",
        "analysis_class": contract["analysis_class"],
        "publication": {
            **contract["publication"],
            "manuscript_page_count": len(PdfReader(str(PUBLICATION_ROOT / "manuscript.pdf")).pages),
            "official_file_count": len(official_files),
        },
        "simulation_design": {
            "species": "human template",
            "anatomy": "MNI152 T1-weighted template",
            "segmentation": "SimNIBS Charm v4.5",
            "trajectory_planner": "PlanTUS",
            "acoustic_solver": "BabelBrain v8.0 viscoelastic propagation and bioheat",
            "target_MNI_mm": {"x": -16.0, "y": -54.0, "z": -37.0},
            "target_description": "anterior-inferior-lateral dentate nucleus",
            "skin_to_target_depth_mm": 57.5,
            "modeled_transducer_offset_from_scalp_mm": 5.0,
            "nominal_focal_depth_mm": 58.0,
            "pulse_duration_s": 0.010,
            "pulse_repetition_frequency_hz": 10.0,
            "duty_cycle_fraction": 0.10,
            "train_duration_s": 5.0,
            "in_situ_derated_Isppa_W_cm2": 10.0,
        },
        "transducer_comparison": {
            "transducers": list(TRANSDUCERS),
            "metric_definitions": [
                "fractional overlap between the -1 dB focal region and target volume",
                "Euclidean focus-target distance",
                "-3 dB focal volume",
                "maximum focal depth",
            ],
            "machine_readable_absolute_values_available": False,
            "formal_digitization_allowed": False,
            "claim_boundary": "Only hardware specifications and qualitative figure-level trade-offs are retained; plotted bar heights are not treated as source data.",
        },
        "navigation_constraints": {
            "simulated_transducer_shifts_mm": [1.0, 3.0],
            "directions": ["X", "Y", "X_plus_Y"],
            "one_mm_shift_effect": "direction-dependent material loss of target overlap in the displayed simulation",
            "three_mm_shift_effect": "critical targeting impairment with minimal target overlap",
            "one_degree_tilt_at_sixty_mm_depth": "approximately one millimetre lateral focal displacement",
            "three_degree_tilt_at_sixty_mm_depth": "approximately three millimetres lateral focal displacement",
            "formal_gate_extension_recommended": "Future formal fields should report navigation uncertainty and include preregistered plus/minus 1 mm and plus/minus 3 mm sensitivity fields.",
        },
        "EEG_artifact_constraints": {
            "observed_pulse_edge_artifact_duration_ms": [1.0, 1.5],
            "artifact_repeats_at_PRF": True,
            "artifact_can_bias_spectral_power_at_PRF": True,
            "example_interpolation_window_ms": [-1.5, 1.5],
            "example_bandpass_hz": [0.2, 500.0],
            "code_repository": github.get("html_url"),
            "repository_commit_from_archive": "956c09e981112778f39df8e5394e9bf2575b9897",
            "repository_license_declared": False,
            "raw_EEG_available": False,
            "acoustic_simulation_code_available": False,
            "use_boundary": "The scripts may inform artifact-control design, but the unlicensed repository is not redistributed as a formal reusable software dependency and contains no raw EEG or acoustic field generator.",
        },
        "gates": gates,
        "formal_acoustic_gap": {
            "current_decision": "methodological_design_prior_only",
            "missing_components": [
                "individual rat CT or validated pseudo-CT anatomy",
                "rat DN, PC, brainstem and cochlear masks",
                "machine-readable raw 3D pressure and temperature fields",
                "protocol-matched hydrophone calibration",
                "three-level convergence audit",
                "navigation uncertainty and shifted-field assets",
                "DN coverage and PC-P95 to DN-P50 selectivity metrics",
            ],
        },
        "allowed_uses": [
            "Define transducer-selection and individualized-anatomy requirements for future formal DN fields.",
            "Require explicit navigation-error sensitivity at one and three millimetres.",
            "Design EEG pulse-edge artifact controls and avoid interpreting PRF-locked spectral peaks as neural entrainment.",
        ],
        "forbidden_uses": [
            "Treat MNI-template figures as a formal skull-aware rat DN acoustic field.",
            "Digitize figure bars into formal pressure, overlap, focal-volume or temperature values.",
            "Claim DN-versus-PC selectivity, hydrophone agreement or thermal safety.",
            "Use SAFE-FUS as a licensed acoustic simulation dependency.",
            "Transfer human transducer rankings or 10 W/cm² settings into a rat DN protocol.",
            "Open direct DN optimization or formal candidate promotion.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in source_paths
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = build_evidence()
    (output_dir / DEFAULT_OUTPUT.name).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    with (output_dir / "human_dcn_transducer_design_constraints.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=TRANSDUCERS[0].keys())
        writer.writeheader()
        writer.writerows(TRANSDUCERS)
    (output_dir / "human_dcn_navigation_constraints.json").write_text(
        json.dumps(payload["navigation_constraints"], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
