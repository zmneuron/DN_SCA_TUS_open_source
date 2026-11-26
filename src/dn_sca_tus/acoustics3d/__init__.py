"""Research-only three-dimensional dentate-nucleus acoustic workflow."""

from .anatomy import build_proxy_masks, load_ratlas_lh_downsampled
from .audit import audit_convergence, audit_field
from .io import sha256_file, summarize_hdf5, write_research_field_hdf5
from .mechanistic import (
    ACOUSTIC_TARGETING_BLOCKED,
    ACOUSTIC_TARGETING_READY,
    AnatomicalEntityRecord,
    AnatomicalMappingContract,
    ConditionSetAudit,
    MechanisticAudit,
    MechanisticCondition,
    MechanisticField3D,
    ThreeLevelConvergenceAudit,
    audit_condition_set,
    audit_mechanistic_field,
    audit_three_level_convergence,
    build_anatomical_mapping,
    load_synthetic_mechanistic_fixture,
    sample_mapping_pressure,
)
from .navigation import (
    FULL_PHYSICS_EXECUTION_MODE,
    NAVIGATION_SHIFTED_FIELD_SCHEMA_VERSION,
    NavigationShiftedFieldAudit,
    audit_navigation_shifted_fields,
)
from .runtime_export import export_research_field_for_runtime, scaffold_dn_to_anatomy_affine
from .schema import Anatomy3D, ConvergenceAudit3D, FieldAudit3D, ResearchField3D
from .simulation import generate_deterministic_fixture, run_kwave_python_cpu

__all__ = [
    "Anatomy3D",
    "ACOUSTIC_TARGETING_BLOCKED",
    "ACOUSTIC_TARGETING_READY",
    "AnatomicalEntityRecord",
    "AnatomicalMappingContract",
    "ConditionSetAudit",
    "ConvergenceAudit3D",
    "FieldAudit3D",
    "MechanisticAudit",
    "MechanisticCondition",
    "MechanisticField3D",
    "ResearchField3D",
    "ThreeLevelConvergenceAudit",
    "audit_condition_set",
    "audit_convergence",
    "audit_field",
    "audit_mechanistic_field",
    "audit_three_level_convergence",
    "build_anatomical_mapping",
    "build_proxy_masks",
    "generate_deterministic_fixture",
    "export_research_field_for_runtime",
    "load_ratlas_lh_downsampled",
    "load_synthetic_mechanistic_fixture",
    "run_kwave_python_cpu",
    "scaffold_dn_to_anatomy_affine",
    "sha256_file",
    "sample_mapping_pressure",
    "summarize_hdf5",
    "write_research_field_hdf5",
]
