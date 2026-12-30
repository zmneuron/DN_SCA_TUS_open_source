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
from .data import CellObservation, MouseRecord, MouseSummary, summarize_dataset, summarize_mouse, validate_mouse_partitions
from .acoustic import AcousticField, TargetingDecision
from .validation import (
    SyntheticValidationResult,
    evaluate_holdout,
    generate_synthetic_records,
    parameter_recovery_error,
    run_synthetic_validation,
)
from .public import PublicRecordMetadata, require_mouse_level_metadata
from .model_hierarchy import (
    LIFParameters,
    ModelComparison,
    compare_model_hierarchy,
    simulate_lif,
)

__all__ = [
    "AdExParameters",
    "ConductanceInput",
    "SimulationConfig",
    "SimulationResult",
    "compute_metrics",
    "simulate_adex",
    "MechanismResult",
    "four_cell_exchange",
    "CellObservation",
    "MouseRecord",
    "MouseSummary",
    "summarize_dataset",
    "summarize_mouse",
    "validate_mouse_partitions",
    "AcousticField",
    "TargetingDecision",
    "SyntheticValidationResult",
    "evaluate_holdout",
    "generate_synthetic_records",
    "parameter_recovery_error",
    "run_synthetic_validation",
    "PublicRecordMetadata",
    "require_mouse_level_metadata",
    "LIFParameters",
    "ModelComparison",
    "compare_model_hierarchy",
    "simulate_lif",
]
