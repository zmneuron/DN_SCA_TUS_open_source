import pytest

from dn_sca_tus.full_network import (
    audit_route_catalog,
    build_default_manifest,
    require_executable_route,
    route_catalog,
)


def test_catalog_declares_five_competitors_but_manifest_registers_four():
    result = audit_route_catalog(build_default_manifest())
    assert result["passed"] is True
    assert [row["route"] for row in result["routes"]] == [
        "sham", "direct_lcn", "sensory_auditory", "off_focus", "thermal",
    ]
    assert result["manifest_routes"] == [
        "direct_lcn", "off_focus", "sensory_auditory", "sham",
    ]


def test_thermal_route_is_explicitly_blocked_without_entering_runner():
    thermal = next(row for row in route_catalog() if row.route == "thermal")
    assert thermal.manifest_registered is False
    assert thermal.status == "blocked"
    with pytest.raises(RuntimeError, match="NO_THERMAL_TRACE"):
        require_executable_route("thermal")


@pytest.mark.parametrize("route", ["sham", "direct_lcn", "sensory_auditory", "off_focus"])
def test_four_manifest_routes_are_executable_engineering_contracts(route):
    contract = require_executable_route(route)
    assert contract.manifest_registered is True
    assert contract.execution_layer == "canonical_runner"
    assert contract.receipt()["biological_validation"] is False


def test_unknown_route_is_rejected():
    with pytest.raises(ValueError, match="unknown TUS route"):
        require_executable_route("not_a_route")
