from __future__ import annotations

import numpy as np
import pytest

from dn_sca_tus.acoustics3d import Anatomy3D, ResearchField3D, generate_deterministic_fixture


def make_anatomy(spacing_mm: float = 0.5) -> Anatomy3D:
    shape = (20, 20, 20)
    brain = np.zeros(shape, dtype=bool)
    brain[2:18, 2:18, 2:18] = True
    dn = np.zeros(shape, dtype=bool)
    dn[9:12, 9:12, 9:12] = True
    pc = np.zeros(shape, dtype=bool)
    pc[2:4, 2:18, 2:18] = True
    skull = np.zeros(shape, dtype=bool)
    skull[1, 1:19, 1:19] = True
    soft = np.zeros(shape, dtype=bool)
    air = ~(brain | skull | soft)
    affine = np.diag([spacing_mm, spacing_mm, spacing_mm, 1.0])
    return Anatomy3D(
        head=np.ones(shape, dtype=np.float32),
        brain_mask=brain,
        skull_mask=skull,
        soft_tissue_mask=soft,
        air_mask=air,
        dn_proxy_mask=dn,
        pc_proxy_mask=pc,
        affine_mm=affine,
        spacing_mm=np.full(3, spacing_mm),
        metadata={"mask_status": "proxy_only"},
    )


def test_fixture_is_hypothesis_only_and_targets_dn() -> None:
    field = generate_deterministic_fixture(make_anatomy(), 1e6, 350.0, 0.05)
    field.validate()
    peak = np.unravel_index(np.argmax(field.pressure_peak_kpa), field.pressure_peak_kpa.shape)
    assert field.evidence_level == "hypothesis_only"
    assert field.simulation_kind == "deterministic_fixture"
    assert field.anatomy.dn_proxy_mask[peak]


def test_formal_evidence_level_is_rejected() -> None:
    fixture = generate_deterministic_fixture(make_anatomy(), 1e6, 350.0, 0.05)
    invalid = ResearchField3D(
        pressure_peak_kpa=fixture.pressure_peak_kpa,
        phase_rad=fixture.phase_rad,
        anatomy=fixture.anatomy,
        carrier_freq_hz=fixture.carrier_freq_hz,
        source_pressure_kpa=fixture.source_pressure_kpa,
        duty_cycle=fixture.duty_cycle,
        evidence_level="formal",
        simulation_kind=fixture.simulation_kind,
    )
    with pytest.raises(ValueError, match="cannot be marked formal"):
        invalid.validate()


def test_proxy_masks_must_not_overlap() -> None:
    anatomy = make_anatomy()
    overlapping = Anatomy3D(
        head=anatomy.head,
        brain_mask=anatomy.brain_mask,
        skull_mask=anatomy.skull_mask,
        soft_tissue_mask=anatomy.soft_tissue_mask,
        air_mask=anatomy.air_mask,
        dn_proxy_mask=anatomy.dn_proxy_mask,
        pc_proxy_mask=anatomy.dn_proxy_mask.copy(),
        affine_mm=anatomy.affine_mm,
        spacing_mm=anatomy.spacing_mm,
    )
    with pytest.raises(ValueError, match="must not overlap"):
        overlapping.validate()

