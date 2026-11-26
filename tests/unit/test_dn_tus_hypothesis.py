from __future__ import annotations

from pathlib import Path

import pytest

from dn_sca_tus.benchmark.dn_tus_hypothesis import (
    BASELINE_STATE_IDS,
    HYPOTHESIS_EVIDENCE_LEVEL,
    HYPOTHESIS_STATUS,
    HypothesisAssetError,
    load_hypothesis_asset_set,
    validate_hypothesis_provenance,
)
from dn_sca_tus.benchmark.dn_tus_schema import (
    CELL_TYPES,
    FormalAdapterBlockedError,
    ResponseSurfaceOutOfHullError,
    StimulationPoint,
)
from dn_sca_tus.paths import package_root
from dn_sca_tus.stimulation.dn_tus_protocol import load_dn_stimulation_protocol


ASSET_ROOT = package_root() / "assets/calibration/dn_tus/hypothesis"


def _point(protocol_kind: str, pressure_kpa: float) -> StimulationPoint:
    if protocol_kind == "enhancement":
        return StimulationPoint(pressure_kpa, 500000.0, 1000.0, 0.1, 0.1, 500.0, 1000.0, 0.0)
    return StimulationPoint(pressure_kpa, 500000.0, 100.0, 0.5, 5.0, 1000.0, 2000.0, 0.0)


@pytest.mark.parametrize("protocol_kind", ["enhancement", "suppression"])
def test_hypothesis_assets_are_independent_and_never_formal(protocol_kind: str):
    assets = load_hypothesis_asset_set(ASSET_ROOT, protocol_kind)
    assert set(assets.surfaces) == set(CELL_TYPES)
    assert len({surface.path for surface in assets.surfaces.values()}) == 3
    assert len(
        {
            (adapter.during_current_pa, adapter.post_current_pa, adapter.post_decay_tau_ms)
            for adapter in assets.adapters.values()
        }
    ) == 3
    for cell_type in CELL_TYPES:
        surface = assets.surfaces[cell_type]
        adapter = assets.adapters[cell_type]
        assert surface.status == HYPOTHESIS_STATUS
        assert surface.evidence_level == HYPOTHESIS_EVIDENCE_LEVEL
        assert adapter.status == HYPOTHESIS_STATUS
        assert adapter.evidence_level == HYPOTHESIS_EVIDENCE_LEVEL
        with pytest.raises(FormalAdapterBlockedError):
            surface.require_formal_adapter_ready(protocol_kind)


@pytest.mark.parametrize("protocol_kind", ["enhancement", "suppression"])
def test_hypothesis_lookup_outputs_pre_during_post_and_rejects_outside_hull(protocol_kind: str):
    assets = load_hypothesis_asset_set(ASSET_ROOT, protocol_kind)
    for cell_type in CELL_TYPES:
        target = assets.target(cell_type, _point(protocol_kind, 200.0))
        assert target.baseline_state_id == BASELINE_STATE_IDS[protocol_kind]
        assert target.evidence_level == HYPOTHESIS_EVIDENCE_LEVEL
        assert target.metrics["pre_rate_hz"] >= 0
        assert target.metrics["during_rate_hz"] >= 0
        assert target.metrics["post_rate_hz"] >= 0
        adapter = assets.adapters[cell_type].adapter_at_pressure(200.0)
        assert adapter.evidence_level == HYPOTHESIS_EVIDENCE_LEVEL
        with pytest.raises(HypothesisAssetError, match="outside"):
            assets.adapters[cell_type].adapter_at_pressure(301.0)
    with pytest.raises(ResponseSurfaceOutOfHullError):
        assets.target(CELL_TYPES[0], _point(protocol_kind, 301.0))


def test_enhancement_and_suppression_encode_distinct_cell_type_mechanisms():
    enhancement = load_hypothesis_asset_set(ASSET_ROOT, "enhancement")
    suppression = load_hypothesis_asset_set(ASSET_ROOT, "suppression")
    point_enhancement = _point("enhancement", 300.0)
    point_suppression = _point("suppression", 300.0)
    dn_e_enhancement = enhancement.target(CELL_TYPES[0], point_enhancement)
    dn_e_suppression = suppression.target(CELL_TYPES[0], point_suppression)
    local_suppression = suppression.target(CELL_TYPES[1], point_suppression)
    no_suppression = suppression.target(CELL_TYPES[2], point_suppression)
    assert dn_e_enhancement.metrics["during_rate_hz"] > dn_e_enhancement.metrics["pre_rate_hz"]
    assert dn_e_suppression.metrics["during_rate_hz"] < dn_e_suppression.metrics["pre_rate_hz"]
    assert local_suppression.metrics["during_rate_hz"] > local_suppression.metrics["pre_rate_hz"]
    assert no_suppression.metrics["during_rate_hz"] > no_suppression.metrics["pre_rate_hz"]


def test_hypothesis_assets_track_locked_normal_v2_parameters():
    for protocol_kind in ("enhancement", "suppression"):
        assets = load_hypothesis_asset_set(ASSET_ROOT, protocol_kind)
        validate_hypothesis_provenance(
            assets,
            package_root() / "models/mainline/normal_v2_parameters.json",
        )


@pytest.mark.parametrize("protocol_kind", ["enhancement", "suppression"])
def test_hypothesis_protocol_references_are_hash_verified(protocol_kind: str):
    protocol_path = (
        package_root()
        / f"assets/protocols/dn_tus/hypothesis/{protocol_kind}_protocol.json"
    )
    protocol = load_dn_stimulation_protocol(protocol_path, verify_assets=True)
    assert protocol.status == HYPOTHESIS_STATUS
    assert protocol.expected_direction == protocol_kind
    assert not protocol.formal_network_allowed
    assert all(reference.evidence_level == HYPOTHESIS_EVIDENCE_LEVEL for reference in protocol.response_surfaces.values())
    assert all(reference.evidence_level == HYPOTHESIS_EVIDENCE_LEVEL for reference in protocol.adapters.values())
