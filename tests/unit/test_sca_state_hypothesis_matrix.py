import pytest

from scripts.research.run_sca_state_hypothesis_matrix import direction_pass


@pytest.mark.parametrize(
    ("delta", "requirement", "expected"),
    [
        (1.0, "increase", True),
        (0.0, "increase", False),
        (-1.0, "decrease", True),
        (0.0, "decrease", False),
        (0.0, "increase_or_no_decrease", True),
        (0.0, "decrease_or_no_increase", True),
    ],
)
def test_direction_pass(delta, requirement, expected):
    assert direction_pass(delta, requirement) is expected


def test_direction_pass_rejects_unknown_rule():
    with pytest.raises(ValueError):
        direction_pass(1.0, "posthoc")
