from pathlib import Path

import nibabel as nib
import numpy as np

from dn_sca_tus.acoustics3d import load_ratlas_lh_downsampled


def write_nifti(path: Path, data: np.ndarray) -> Path:
    nib.save(nib.Nifti1Image(data, np.eye(4)), path)
    return path


def test_ratlas_atlas_labels_replace_geometric_pc_shell(tmp_path):
    shape = (20, 20, 20)
    brain = np.zeros(shape, dtype=np.float32)
    brain[2:18, 2:18, 2:18] = 10.0
    head = brain.copy()
    head[1:19, 1:19, 1:19] += 20.0
    atlas = np.zeros(shape, dtype=np.uint16)
    atlas[3:7, 3:7, 3:7] = 4
    atlas[13:17, 13:17, 13:17] = 5
    anatomy = load_ratlas_lh_downsampled(
        write_nifti(tmp_path / "head.nii", head),
        write_nifti(tmp_path / "brain.nii", brain),
        2,
        dn_center_mm=(10.0, 10.0, 10.0),
        dn_radii_mm=(1.0, 1.0, 1.0),
        atlas_path=write_nifti(tmp_path / "atlas.nii", atlas),
        pc_region_label_ids=(4, 5),
    )
    assert np.any(anatomy.pc_proxy_mask)
    assert not np.any(anatomy.pc_proxy_mask & anatomy.dn_proxy_mask)
    assert anatomy.metadata["pc_proxy_evidence"] == "atlas_region_proxy_not_purkinje_cell_layer"
    assert anatomy.metadata["pc_region_label_ids"] == [4, 5]
    assert anatomy.metadata["pc_proxy_dn_exclusion_source"] == "stereotactic_dn_proxy_subtraction"
    assert anatomy.metadata["pc_dn_spatial_identifiability_status"] == "failed_v55_cross_atlas"


def test_ratlas_atlas_grid_mismatch_is_rejected(tmp_path):
    shape = (20, 20, 20)
    head = np.ones(shape, dtype=np.float32)
    brain = np.ones(shape, dtype=np.float32)
    brain[[0, -1], :, :] = 0
    atlas = np.zeros((19, 20, 20), dtype=np.uint16)
    with np.testing.assert_raises_regex(ValueError, "share the fused-head grid"):
        load_ratlas_lh_downsampled(
            write_nifti(tmp_path / "head.nii", head),
            write_nifti(tmp_path / "brain.nii", brain),
            2,
            atlas_path=write_nifti(tmp_path / "atlas.nii", atlas),
        )
