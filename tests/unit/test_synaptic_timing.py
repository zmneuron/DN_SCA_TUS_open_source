import pytest

from dn_sca_tus.full_network import ShortTermDepression, effective_event_weights, release_fractions


def test_regular_pc_train_depresses_with_common_event_time_axis():
    params = ShortTermDepression(0.5, 50.0)
    weights = effective_event_weights([i * 20.0 for i in range(100)], 0.8, params)
    assert weights[0] == pytest.approx(0.4)
    assert weights[-1] < weights[0]
    assert len(weights) == 100


def test_burst_pause_train_has_lower_mean_release_than_regular_train():
    params = ShortTermDepression(0.5, 50.0)
    regular = [i * 20.0 for i in range(100)]
    burst = [b * 400.0 + i * 5.0 for b in range(5) for i in range(20)]
    assert sum(release_fractions(burst, params)) < sum(release_fractions(regular, params))


def test_event_times_must_be_strictly_increasing():
    with pytest.raises(ValueError):
        release_fractions([0.0, 20.0, 20.0], ShortTermDepression(0.5, 50.0))

