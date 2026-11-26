#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v58_whs_v4_coordinate_pilot"
RAW_ROOT = PACK_ROOT / "raw"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = METADATA_ROOT / "coordinate_reprocessing_contract.json"
V4_ANCHOR_PATH = (
    ROOT
    / "research/open_data_v57_whs_purkinje_histology/raw/Rat25205_anchoring_parv.json"
)
OUTPUT = DERIVED_ROOT / "whs_v4_coordinate_reprocessing_pilot.json"


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def qt_number(value: float) -> str:
    return format(float(np.float32(value)), ".6g")


def serialized_point(point: np.ndarray) -> str:
    return ",".join(qt_number(value) for value in point)


def load_official_points(path: Path) -> np.ndarray:
    payload = json.loads(path.read_text(encoding="utf-8"))
    blocks = [
        np.asarray(group["triplets"], dtype=np.float32).reshape((-1, 3))
        for group in payload
    ]
    return np.concatenate(blocks, axis=0)


def parse_fixture_anchor(path: Path, section_id: str) -> dict[str, Any]:
    root = ET.parse(path).getroot()
    matches = [
        item
        for item in root.findall("slice")
        if f"__{section_id}." in item.attrib["filename"]
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one XML section for {section_id}, found {len(matches)}")
    item = matches[0]
    anchoring = {
        key: float(values[0])
        for key, values in parse_qs(item.attrib["anchoring"]).items()
    }
    return {
        "filename": item.attrib["filename"],
        "width": int(item.attrib["width"]),
        "height": int(item.attrib["height"]),
        "origin": [anchoring[f"o{axis}"] for axis in "xyz"],
        "u": [anchoring[f"u{axis}"] for axis in "xyz"],
        "v": [anchoring[f"v{axis}"] for axis in "xyz"],
    }


def extract_grouped_object_pixels(
    segmentation_path: Path,
    grouped_report_path: Path,
    *,
    minimum_pixels: int,
    threshold: int,
) -> tuple[np.ndarray, dict[str, int]]:
    segmentation = np.asarray(Image.open(segmentation_path).convert("RGB"))
    grouped_report = np.asarray(Image.open(grouped_report_path).convert("RGB"))
    if segmentation.shape != grouped_report.shape:
        raise ValueError("Fixture segmentation and grouped report dimensions differ")

    candidate = segmentation.max(axis=2) <= threshold
    structure = np.asarray([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=np.uint8)
    labels, _ = ndimage.label(candidate, structure=structure)
    component_sizes = np.bincount(labels.ravel())
    retained_components = component_sizes >= minimum_pixels
    retained_components[0] = False
    retained = retained_components[labels]
    retained[[0, -1], :] = False
    retained[:, [0, -1]] = False
    retained_before_grouping = int(retained.sum())
    retained &= grouped_report.max(axis=2) > threshold

    y, x = np.nonzero(retained)
    points = np.column_stack((x, y)).astype(np.float32, copy=False)
    return points, {
        "image_width": int(segmentation.shape[1]),
        "image_height": int(segmentation.shape[0]),
        "candidate_black_pixels": int(candidate.sum()),
        "retained_object_pixels_before_group_filter": retained_before_grouping,
        "retained_grouped_pixels": int(len(points)),
    }


def project_linear_float32(
    image_points: np.ndarray,
    *,
    image_width: int,
    image_height: int,
    anchor: dict[str, Any],
) -> np.ndarray:
    anchor_width = np.float32(anchor["width"])
    anchor_height = np.float32(anchor["height"])
    origin = np.asarray(anchor["origin"], dtype=np.float32)
    u = np.asarray(anchor["u"], dtype=np.float32)
    v = np.asarray(anchor["v"], dtype=np.float32)

    scaled_x = np.asarray(
        image_points[:, 0].astype(np.float64) / image_width * anchor["width"],
        dtype=np.float32,
    )
    scaled_y = np.asarray(
        image_points[:, 1].astype(np.float64) / image_height * anchor["height"],
        dtype=np.float32,
    )
    u_coefficients = np.asarray(u / anchor_width, dtype=np.float32)
    v_coefficients = np.asarray(v / anchor_height, dtype=np.float32)
    projected = np.empty((len(image_points), 3), dtype=np.float32)
    for axis in range(3):
        projected[:, axis] = np.asarray(
            np.asarray(scaled_x * u_coefficients[axis], dtype=np.float32)
            + np.asarray(scaled_y * v_coefficients[axis], dtype=np.float32)
            + origin[axis],
            dtype=np.float32,
        )
    return projected


class Triangle:
    def __init__(self, a: int, b: int, c: int, vertices: list[np.ndarray]):
        self.vertices = (a, b, c)
        self.edges = tuple(
            tuple(sorted((left, right)))
            for left, right in ((a, b), (a, c), (c, b))
        )
        source_a, source_b, source_c = (
            np.asarray(vertices[index], dtype=np.float32) for index in (a, b, c)
        )
        target_a = source_a[2:].astype(np.float64)
        target_b = source_b[2:].astype(np.float64)
        target_c = source_c[2:].astype(np.float64)
        self.source_a = source_a[:2].astype(np.float64)
        self.source_ab = source_b[:2].astype(np.float64) - self.source_a
        self.source_ac = source_c[:2].astype(np.float64) - self.source_a
        matrix = np.asarray(
            [
                [target_b[0] - target_a[0], target_b[1] - target_a[1], 0.0],
                [target_c[0] - target_a[0], target_c[1] - target_a[1], 0.0],
                [target_a[0], target_a[1], 1.0],
            ]
        )
        self.decomposition = np.linalg.inv(matrix)
        a2 = self._distance2(target_b, target_c)
        b2 = self._distance2(target_a, target_c)
        c2 = self._distance2(target_a, target_b)
        fa = a2 * (b2 + c2 - a2)
        fb = b2 * (c2 + a2 - b2)
        fc = c2 * (a2 + b2 - c2)
        self.denominator = fa + fb + fc
        self.center_numerator = fa * target_a + fb * target_b + fc * target_c
        self.radius2_denominator = self._distance2(
            target_a * self.denominator,
            self.center_numerator,
        )

    @staticmethod
    def _distance2(left: np.ndarray, right: np.ndarray) -> float:
        delta = left - right
        return float(delta @ delta)

    def barycentric(self, point: np.ndarray) -> np.ndarray:
        return np.asarray([point[0], point[1], 1.0]) @ self.decomposition

    def contains(self, point: np.ndarray) -> bool:
        coordinates = self.barycentric(point)
        return bool(
            coordinates[0] >= 0
            and coordinates[0] <= 1
            and coordinates[1] >= 0
            and coordinates[1] <= 1
            and coordinates[0] + coordinates[1] <= 1
        )

    def circumcircle_contains(self, point: np.ndarray) -> bool:
        return self._distance2(
            point * self.denominator,
            self.center_numerator,
        ) < self.radius2_denominator

    def transform(self, point: np.ndarray) -> np.ndarray | None:
        coordinates = self.barycentric(point)
        if (
            coordinates[0] < 0
            or coordinates[0] > 1
            or coordinates[1] < 0
            or coordinates[1] > 1
            or coordinates[0] + coordinates[1] > 1
        ):
            return None
        transformed = (
            self.source_a
            + self.source_ab * coordinates[0]
            + self.source_ac * coordinates[1]
        )
        return transformed.astype(np.float32)


class NutilNonlinearTransform:
    def __init__(self, width: int, height: int, markers: list[list[float]]):
        width32 = np.float32(width)
        height32 = np.float32(height)
        vertices = [
            np.asarray(values, dtype=np.float32)
            for values in (
                (-0.1 * width32, -0.1 * height32, -0.1 * width32, -0.1 * height32),
                (1.1 * width32, -0.1 * height32, 1.1 * width32, -0.1 * height32),
                (-0.1 * width32, 1.1 * height32, -0.1 * width32, 1.1 * height32),
                (1.1 * width32, 1.1 * height32, 1.1 * width32, 1.1 * height32),
            )
        ]
        triangles = [Triangle(0, 1, 2, vertices), Triangle(1, 2, 3, vertices)]
        edge_counts: Counter[tuple[int, int]] = Counter()
        for triangle in triangles:
            edge_counts.update(triangle.edges)
            edge_counts.update(triangle.edges)
        edge_counts[(1, 2)] = 2
        seen: set[tuple[int, int]] = set()
        for raw_marker in markers:
            marker = np.asarray(raw_marker, dtype=np.float32)
            target = marker[2:].astype(np.float64)
            code = (
                int(np.trunc(np.float32(target[0]))),
                int(np.trunc(np.float32(target[1]))),
            )
            if code in seen:
                continue
            seen.add(code)
            if not any(triangle.contains(target) for triangle in triangles):
                continue
            retained: list[Triangle] = []
            for triangle in triangles:
                if triangle.circumcircle_contains(target):
                    for edge in triangle.edges:
                        edge_counts[edge] -= 1
                else:
                    retained.append(triangle)
            new_index = len(vertices)
            vertices.append(marker)
            additions = [
                Triangle(left, right, new_index, vertices)
                for left in range(new_index - 1)
                for right in range(left + 1, new_index)
                if edge_counts[(left, right)] == 1
            ]
            for triangle in additions:
                edge_counts.update(triangle.edges)
            triangles = retained + additions
        self.triangles = triangles

    def transform(self, point: np.ndarray) -> np.ndarray | None:
        point64 = np.asarray(point, dtype=np.float32).astype(np.float64)
        for triangle in self.triangles:
            transformed = triangle.transform(point64)
            if transformed is not None:
                return transformed
        return None


def extent(points: np.ndarray) -> dict[str, list[float]]:
    return {
        "minimum": [float(value) for value in points.min(axis=0)],
        "maximum": [float(value) for value in points.max(axis=0)],
    }


def build_audit() -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_coordinate_reproduction_metrics":
        raise ValueError("v58 coordinate contract is not frozen")
    for relative_path, expected_digest in contract["fixture_sha256"].items():
        path = PACK_ROOT / relative_path
        if digest(path) != expected_digest:
            raise ValueError(f"Fixture hash mismatch: {relative_path}")

    rules = contract["source_faithful_rules"]
    image_points, extraction = extract_grouped_object_pixels(
        RAW_ROOT / "s026_input_FinalSegmentation.png",
        RAW_ROOT
        / "ext-d000008_PVRat_25205_Samp1_resize15__s026_thumbnail_FinalSegmentation.png",
        minimum_pixels=int(rules["minimum_object_pixels"]),
        threshold=int(rules["channel_tolerance"]),
    )
    anchor = parse_fixture_anchor(
        RAW_ROOT / "25205_PVRat_attemptArthur_curIEB.xml", "s026"
    )
    computed = project_linear_float32(
        image_points,
        image_width=extraction["image_width"],
        image_height=extraction["image_height"],
        anchor=anchor,
    )
    official = load_official_points(RAW_ROOT / "3D_slice__s026.json")

    computed_counter = Counter(serialized_point(point) for point in computed)
    official_counter = Counter(serialized_point(point) for point in official)
    exact_matches = int(sum((computed_counter & official_counter).values()))
    nearest_distances = cKDTree(computed).query(official, k=1, workers=-1)[0]
    count_difference = abs(len(computed) - len(official)) / len(official)
    median_distance = float(np.median(nearest_distances))
    p95_distance = float(np.quantile(nearest_distances, 0.95))
    thresholds = contract["pre_registered_thresholds"]
    threshold_results = {
        "point_count_relative_difference": bool(
            count_difference <= thresholds["point_count_relative_difference_max"]
        ),
        "nearest_neighbor_median": bool(
            median_distance <= thresholds["nearest_neighbor_median_atlas_voxels_max"]
        ),
        "nearest_neighbor_p95": bool(
            p95_distance <= thresholds["nearest_neighbor_p95_atlas_voxels_max"]
        ),
    }
    coordinate_formula_reproduced = all(threshold_results.values())

    v4_anchor = json.loads(V4_ANCHOR_PATH.read_text(encoding="utf-8"))
    marker_counts = [len(section.get("markers", [])) for section in v4_anchor["slices"]]
    fixture_name_matches = [
        section["filename"]
        for section in v4_anchor["slices"]
        if "s026" in section["filename"]
    ]
    nonlinear_self_check: dict[str, Any] = {
        "implementation_available": True,
        "source_equivalent_algorithm_claimed": True,
        "official_v4_point_cloud_reference_available": False,
        "official_v4_point_cloud_reproduction_validated": False,
    }
    first_section = v4_anchor["slices"][0]
    transform = NutilNonlinearTransform(
        first_section["width"], first_section["height"], first_section["markers"]
    )
    marker_errors = []
    for marker in first_section["markers"]:
        transformed = transform.transform(np.asarray(marker[2:], dtype=np.float32))
        if transformed is not None:
            marker_errors.append(
                float(
                    np.linalg.norm(
                        transformed.astype(np.float64)
                        - np.asarray(marker[:2], dtype=np.float32).astype(np.float64)
                    )
                )
            )
    nonlinear_self_check.update(
        {
            "self_check_section": first_section["filename"],
            "marker_count": len(first_section["markers"]),
            "marker_transform_count": len(marker_errors),
            "marker_interpolation_error_max_pixels": (
                max(marker_errors) if marker_errors else None
            ),
            "interpretation": (
                "Marker interpolation is an internal implementation check, not an independent "
                "validation against an official WHS v4 Nutil point-cloud export."
            ),
        }
    )

    payload = {
        "schema_version": "dnsca.whs_v4_coordinate_reprocessing_pilot.v1",
        "status": (
            "v2_nutil_coordinate_formula_reproduced_but_v4_nonlinear_reprocessing_and_purkinje_identity_unvalidated"
            if coordinate_formula_reproduced
            else "v2_nutil_coordinate_formula_reproduction_failed"
        ),
        "contract": contract,
        "fixture_audit": {
            "animal_id": "25205",
            "section_id": "s026",
            "anchor": anchor,
            "extraction": extraction,
            "computed_point_count": int(len(computed)),
            "official_point_count": int(len(official)),
            "point_count_absolute_difference": int(abs(len(computed) - len(official))),
            "point_count_relative_difference": float(count_difference),
            "exact_serialized_match_count": exact_matches,
            "exact_serialized_match_fraction_of_official": exact_matches / len(official),
            "nearest_neighbor_distance_atlas_voxels": {
                "median": median_distance,
                "p95": p95_distance,
                "maximum": float(nearest_distances.max()),
            },
            "computed_extent": extent(computed),
            "official_extent": extent(official),
            "extent_absolute_difference": {
                "minimum": [
                    float(value)
                    for value in np.abs(computed.min(axis=0) - official.min(axis=0))
                ],
                "maximum": [
                    float(value)
                    for value in np.abs(computed.max(axis=0) - official.max(axis=0))
                ],
            },
            "threshold_results": threshold_results,
        },
        "v4_anchor_audit": {
            "path": str(V4_ANCHOR_PATH.relative_to(ROOT)),
            "target": v4_anchor.get("target"),
            "target_resolution": v4_anchor.get("target-resolution"),
            "section_count": len(v4_anchor["slices"]),
            "marker_count_range": [min(marker_counts), max(marker_counts)],
            "legacy_fixture_s026_explicit_filename_matches": fixture_name_matches,
            "legacy_fixture_to_v4_section_mapping_available": bool(fixture_name_matches),
            "corresponding_v4_input_segmentation_available": False,
            "corresponding_v4_grouped_atlas_report_available": False,
            "nonlinear_transform": nonlinear_self_check,
        },
        "gates": {
            "coordinate_contract_frozen_before_metrics": True,
            "fixture_hashes_verified": True,
            "v2_linear_coordinate_formula_reproduced": coordinate_formula_reproduced,
            "v4_nonlinear_transform_implementation_available": True,
            "v4_nonlinear_transform_independently_validated": False,
            "v4_fixture_section_mapping_available": bool(fixture_name_matches),
            "v4_reprocessing_software_validated": False,
            "v4_full_reprocessing_allowed": False,
            "purkinje_specific_identity_available": False,
            "purkinje_soma_layer_mask_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "blockers": [
            "No official WHS v4 Nutil point-cloud export is available for independent nonlinear-transform reproduction.",
            "The legacy v2 s026 fixture has no explicit filename mapping in the 54-section WHS v4 anchoring file.",
            "The corresponding WHS v4 input segmentation and grouped atlas-report image are not locally available.",
            "Parvalbumin object identity is not Purkinje-cell specific and does not define a Purkinje soma-layer mask.",
            "Coordinate-software reproduction is not biological or direct-DN mechanism validation.",
        ],
        "interpretation": (
            "The preregistered WHS v2 fixture reproduces the Nutil linear coordinate formula "
            "within the frozen count and nearest-neighbor thresholds. The nonlinear marker "
            "algorithm is implemented from source and passes only an internal marker check; "
            "without an official WHS v4 point cloud, explicit section mapping, matching input "
            "segmentation and grouped atlas image, complete v4 reprocessing remains blocked."
        ),
    }
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_audit()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output_path = args.output_dir / OUTPUT.name
    output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
