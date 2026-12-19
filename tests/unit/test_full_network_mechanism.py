import math

from dn_sca_tus.full_network import (
    AcousticExposure,
    NetworkState,
    build_default_manifest,
    four_network_exchange,
)


def test_four_network_exchange_uses_one_scaffold_and_closes_algebra():
    exposure = AcousticExposure("direct_lcn", 500.0, 480.0, 1000.0, 0.5, "Lat_E_L")
    result = four_network_exchange(
        build_default_manifest(),
        disease_input=NetworkState(
            "D",
            {"purkinje_to_dn_excitatory_glutamatergic": 1.1},
            {},
        ),
        tus_input=NetworkState(
            "U",
            {"purkinje_to_dn_excitatory_glutamatergic": 0.9},
            {},
            tus_route="direct_lcn",
            exposure=exposure,
            tus_gain_nS_per_pa=1e-5,
        ),
        disease_intrinsic={"Lat_E_L": {"bias_pA": 185.0}},
        tus_intrinsic={"Lat_E_L": {"bias_pA": 190.0}},
        seed=11,
        duration_ms=5.0,
    )
    assert set(result.readouts) == {"DD", "UD", "DU", "UU"}
    assert "Lat_E_L" in result.population_readouts["DD"]
    assert "firing_rate_hz" in result.population_readouts["DD"]["Lat_E_L"]
    assert result.evidence_label == "engineering_decomposition"
    assert math.isclose(
        result.delta_total,
        result.delta_input + result.delta_intrinsic + result.interaction,
        rel_tol=0.0,
        abs_tol=1e-12,
    )
    assert all(value >= 0 for value in result.readouts.values())


def test_four_network_exchange_supports_population_firing_rate_metric():
    result = four_network_exchange(
        build_default_manifest(),
        disease_input=NetworkState("D", {}, {}),
        tus_input=NetworkState("U", {}, {}),
        disease_intrinsic={},
        tus_intrinsic={},
        seed=12,
        duration_ms=5.0,
        metric="firing_rate_hz",
    )
    assert all(value >= 0 for value in result.readouts.values())
    assert result.population_readouts["UU"]["Lat_E_L"]["firing_rate_hz"] >= 0


def test_mechanism_receipt_serializes_undefined_interval_metrics_as_null():
    result = four_network_exchange(
        build_default_manifest(),
        disease_input=NetworkState("D", {}, {}),
        tus_input=NetworkState("U", {}, {}),
        disease_intrinsic={},
        tus_intrinsic={},
        seed=12,
        duration_ms=1.0,
        metric="isi_cv",
    )
    payload = result.to_dict()
    assert payload["readouts"] == {"DD": None, "UD": None, "DU": None, "UU": None}
    assert payload["population_readouts"]["DD"]["Lat_E_L"]["isi_cv"] is None


def test_intrinsic_override_rejects_unknown_field():
    try:
        four_network_exchange(
            build_default_manifest(),
            disease_input=NetworkState("D", {}, {}),
            tus_input=NetworkState("U", {}, {}),
            disease_intrinsic={"Lat_E_L": {"unknown": 1.0}},
            tus_intrinsic={},
            duration_ms=1.0,
        )
    except ValueError as exc:
        assert "Unknown intrinsic override field" in str(exc)
    else:
        raise AssertionError("unknown intrinsic field was accepted")
