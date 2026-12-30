from __future__ import annotations


def validate_alpha(alpha: float) -> float:
    value = float(alpha)
    if not 0.0 <= value <= 1.0:
        raise ValueError("PC-to-DN retention alpha must be within [0, 1]")
    return value


def retained_pc_inhibition(healthy_conductance_ns: float, alpha: float) -> float:
    return float(healthy_conductance_ns) * validate_alpha(alpha)
