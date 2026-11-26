from __future__ import annotations

import numpy as np

from dn_sca_tus.acoustics3d import audit_convergence, audit_field, generate_deterministic_fixture

from test_acoustics3d_schema import make_anatomy


def test_research_audit_passes_but_never_allows_formal_use() -> None:
    field = generate_deterministic_fixture(make_anatomy(), 1e6, 350.0, 0.05, lateral_fwhm_mm=1.0)
    report = audit_field(field, temperature_rise_c=0.2)
    assert report.passed_research_gates
    assert not report.eligible_for_formal_use
    assert report.metrics["mechanical_index_screening"] < 1.9
    assert report.metrics["pc_p95_to_dn_p50_ratio"] <= 0.25


def test_audit_rejects_pc_off_target_and_safety_limits() -> None:
    field = generate_deterministic_fixture(make_anatomy(), 1e6, 2500.0, 0.5, lateral_fwhm_mm=20.0)
    report = audit_field(field, temperature_rise_c=1.2)
    assert "pc_off_target_ratio_exceeded" in report.failures
    assert "mechanical_index_limit_exceeded" in report.failures
    assert "temperature_rise_limit_exceeded" in report.failures


def test_convergence_detects_nonconverged_amplitude() -> None:
    anatomy = make_anatomy()
    first = generate_deterministic_fixture(anatomy, 1e6, 350.0, 0.05)
    second = generate_deterministic_fixture(anatomy, 1e6, 250.0, 0.05)
    report = audit_convergence([first, second])
    assert not report.passed
    assert "dn_p50_not_converged" in report.failures

