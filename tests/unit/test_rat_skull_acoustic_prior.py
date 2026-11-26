from scripts.research.build_rat_skull_acoustic_prior import build_prior


def test_rat_skull_prior_uses_real_hydrophone_aggregate_but_not_formal_field():
    payload = build_prior()
    assert payload["data_availability"]["public_raw_pressure_scans"] is False
    assert payload["experiment"]["skull_count"] == 2
    assert payload["experiment"]["thermal_effects_evaluated"] is False
    assert any("Declare a registered DN-selective" in item for item in payload["forbidden_uses"])


def test_rat_skull_prior_preserves_frequency_dependent_loss():
    payload = build_prior()
    rows = payload["frequency_aggregate"]
    losses = [row["lateral_transmission_loss_percent_mean"] for row in rows]
    widths = [row["fwhm_x_increase_percent_mean"] for row in rows]
    assert losses == sorted(losses)
    assert widths == sorted(widths)
