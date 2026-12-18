"""Data-constrained final single-cell model.

This package is an additive, evidence-gated implementation of the model
specified in ``audits/2026-12-15/LAT-rebuild/FINAL_MODEL_SPEC.md``.  It is
usable with public healthy-cell data and synthetic perturbations.  SCA and
ultrasound claims remain blocked until the corresponding observations are
provided.
"""

from .core import (
    AdExParameters,
    ConductanceInput,
    SimulationConfig,
    SimulationResult,
    compute_metrics,
    simulate_adex,
)
from .mechanism import MechanismResult, four_cell_exchange

__all__ = [
    "AdExParameters",
    "ConductanceInput",
    "SimulationConfig",
    "SimulationResult",
    "compute_metrics",
    "simulate_adex",
    "MechanismResult",
    "four_cell_exchange",
]
