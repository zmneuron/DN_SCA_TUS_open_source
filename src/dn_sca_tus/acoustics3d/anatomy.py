from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from scipy import ndimage

from .schema import Anatomy3D


def _world_grid(shape: tuple[int, int, int], affine_mm: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    indices = np.indices(shape, dtype=np.float32)
    world = np.einsum("ij,jxyz->ixyz", affine_mm[:3, :3], indices) + affine_mm[:3, 3, None, None, None]
    return world[0], world[1], world[2]


def _ellipsoid_mask(
    shape: tuple[int, int, int],
    affine_mm: np.ndarray,
    center_mm: np.ndarray,
    radii_mm: np.ndarray,
) -> np.ndarray:
    x_mm, y_mm, z_mm = _world_grid(shape, affine_mm)
    distance = (
        ((x_mm - center_mm[0]) / radii_mm[0]) ** 2
        + ((y_mm - center_mm[1]) / radii_mm[1]) ** 2
        + ((z_mm - center_mm[2]) / radii_mm[2]) ** 2
    )
    return distance <= 1.0


def build_proxy_masks(
    brain_mask: np.ndarray,
    affine_mm: np.ndarray,
    dn_center_mm: np.ndarray,
    dn_radii_mm: np.ndarray,
    pc_shell_thickness_mm: float,
    spacing_mm: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    dn_mask = _ellipsoid_mask(brain_mask.shape, affine_mm, dn_center_mm, dn_radii_mm) & brain_mask
    iterations = max(1, int(round(pc_shell_thickness_mm / float(np.mean(spacing_mm)))))
    inner = ndimage.binary_erosion(brain_mask, iterations=iterations)
    pc_shell = brain_mask & ~inner
    y_world = _world_grid(brain_mask.shape, affine_mm)[1]
    posterior_cut = float(dn_center_mm[1] + 2.5)
    pc_mask = pc_shell & (y_world <= posterior_cut) & ~ndimage.binary_dilation(dn_mask, iterations=iterations)
    return dn_mask.astype(bool), pc_mask.astype(bool)


def load_ratlas_lh_downsampled(
    head_path: Path,
    brain_path: Path,
    downsample_factor: int,
    dn_center_mm: tuple[float, float, float] = (-1.6, -6.1, -2.5),
    dn_radii_mm: tuple[float, float, float] = (0.8, 1.1, 0.8),
    pc_shell_thickness_mm: float = 0.3,
    atlas_path: Path | None = None,
    pc_region_label_ids: tuple[int, ...] = (4, 5),
) -> Anatomy3D:
    if downsample_factor < 1:
        raise ValueError("downsample_factor must be positive")
    try:
        import nibabel as nib
    except ImportError as exc:
        raise RuntimeError("nibabel is required for Ratlas-LH anatomy") from exc

    head_image = nib.load(str(head_path))
    brain_image = nib.load(str(brain_path))
    head_native = np.asarray(head_image.dataobj, dtype=np.float32)
    brain_native = np.asarray(brain_image.dataobj, dtype=np.float32)
    zoom = (1.0 / downsample_factor,) * 3
    head = ndimage.zoom(head_native, zoom=zoom, order=1, prefilter=False).astype(np.float32)
    brain_values = ndimage.zoom(brain_native, zoom=zoom, order=0, prefilter=False)
    brain_mask = brain_values > 0

    residual = np.clip(head - brain_values, 0.0, None)
    positive = residual[residual > 0]
    if positive.size == 0:
        raise ValueError("Ratlas-LH residual contains no skull proxy signal")
    skull_threshold = float(np.percentile(positive, 65.0))
    head_mask = head > 0
    skull_mask = (residual >= skull_threshold) & ndimage.binary_dilation(brain_mask, iterations=3)
    skull_mask &= ~brain_mask
    soft_mask = head_mask & ~brain_mask & ~skull_mask
    air_mask = ~head_mask

    affine_mm = np.asarray(head_image.affine, dtype=float).copy()
    affine_mm[:3, :3] *= downsample_factor
    spacing_mm = np.asarray(head_image.header.get_zooms()[:3], dtype=float) * downsample_factor
    dn_mask, pc_mask = build_proxy_masks(
        brain_mask,
        affine_mm,
        np.asarray(dn_center_mm, dtype=float),
        np.asarray(dn_radii_mm, dtype=float),
        pc_shell_thickness_mm,
        spacing_mm,
    )
    pc_proxy_definition = "posterior brain surface shell"
    pc_proxy_evidence = "geometric_surface_proxy"
    if atlas_path is not None:
        atlas_image = nib.load(str(atlas_path))
        if atlas_image.shape != head_image.shape or not np.allclose(atlas_image.affine, head_image.affine):
            raise ValueError("Ratlas-LH atlas must share the fused-head grid and affine")
        atlas_native = np.asarray(atlas_image.dataobj)
        atlas_values = ndimage.zoom(atlas_native, zoom=zoom, order=0, prefilter=False)
        pc_mask = np.isin(atlas_values, pc_region_label_ids) & brain_mask & ~dn_mask
        if not np.any(pc_mask):
            raise ValueError("Ratlas-LH cerebellar cortical PC-region proxy is empty")
        pc_proxy_definition = "Ratlas-LH cerebellar molecular and granule-layer labels"
        pc_proxy_evidence = "atlas_region_proxy_not_purkinje_cell_layer"
    metadata: dict[str, Any] = {
        "dataset": "Ratlas-LH",
        "mask_status": "proxy_only_missing_registered_dn_and_pc_masks",
        "pc_proxy_dn_exclusion_source": "stereotactic_dn_proxy_subtraction",
        "pc_dn_spatial_identifiability_status": "failed_v55_cross_atlas",
        "pc_dn_spatial_identifiability_note": (
            "Ratlas labels 4/5 are a broad cerebellar cortical-region proxy; "
            "the ~dn_mask operation is an engineered exclusion and not native atlas resolution."
        ),
        "dn_proxy_center_mm": list(dn_center_mm),
        "dn_proxy_radii_mm": list(dn_radii_mm),
        "pc_proxy_definition": pc_proxy_definition,
        "pc_proxy_evidence": pc_proxy_evidence,
        "pc_region_label_ids": list(pc_region_label_ids) if atlas_path is not None else [],
        "downsample_factor": downsample_factor,
    }
    anatomy = Anatomy3D(
        head=head,
        brain_mask=brain_mask.astype(bool),
        skull_mask=skull_mask.astype(bool),
        soft_tissue_mask=soft_mask.astype(bool),
        air_mask=air_mask.astype(bool),
        dn_proxy_mask=dn_mask,
        pc_proxy_mask=pc_mask,
        affine_mm=affine_mm,
        spacing_mm=spacing_mm,
        metadata=metadata,
    )
    anatomy.validate()
    return anatomy
