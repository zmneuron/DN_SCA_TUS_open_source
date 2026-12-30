from __future__ import annotations

import pytest

from dn_sca_tus.full_network.backend_capability import (
    BackendCapabilityBlockedError,
    inspect_canonical_backend,
)


def test_current_backend_is_audited_as_legacy_current_and_conductance_events():
    report = inspect_canonical_backend()
    assert report.legacy_signed_current is True
    assert report.graph_synaptic_conductance_events is True
    assert report.receptor_ports == ("EX", "IN", "SLOW", "LATIN", "G_FAST", "G_K_US", "G_GABA_TONIC")
    assert report.membrane_state_slots == 7
    assert report.evidence_level == "engineering_source_audit"


def test_current_backend_exposes_explicit_continuous_tus_transport():
    report = inspect_canonical_backend()
    assert report.continuous_external_conductance is True
    assert report.canonical_tus_conductance_allowed is True
    report.require_continuous_tus_conductance()


def test_capability_receipt_contains_source_hashes():
    report = inspect_canonical_backend()
    receipt = report.receipt()
    assert set(receipt["source_hashes"]) == set(report.source_hashes)
    assert all(len(value) == 64 for value in report.source_hashes.values())


def test_comments_do_not_advertise_continuous_tus_conductance(tmp_path):
    (tmp_path / "neural.py").write_text("peak_nS = 1\n", encoding="utf-8")
    (tmp_path / "neural_kernel.c").write_text(
        "/* g_fast_ns g_k_us_ns g_gaba_tonic_ns */\n"
        "int placeholder(void) { return 0; }\n",
        encoding="utf-8",
    )
    report = inspect_canonical_backend(tmp_path)
    assert report.continuous_external_conductance is False
    assert "BACKEND_UNSUPPORTED_CONTINUOUS_TUS_CONDUCTANCE" in report.blocked_reasons
