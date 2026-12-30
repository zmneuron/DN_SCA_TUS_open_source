"""Executable specification for the reconstructed SCA-LCN-TUS network.

This package does not replace the legacy BSB/NEST runner.  It defines the
single scaffold, condition contract and route-separated ultrasound interface
that a full-network runner must satisfy.
"""

from .spec import (
    ConditionSpec,
    FullNetworkManifest,
    PathwaySpec,
    PopulationSpec,
    TUSSpec,
    build_default_manifest,
)
from .behavior import BehaviorMetrics, summarize_behavior
from .beam import BeamPolicy, TrialSlot, beam_plan, freeze_beam_plan, evaluate_beam, read_schedule
from .conditions import ConditionRun, assert_same_scaffold, make_condition_run
from .tus import AcousticExposure, MeasuredFieldPrior, TransferOutput, apply_transfer, load_measured_field_prior, pulse_overlap_fraction
from .disease import DiseaseProfile, IntakeReview, load_subtype_intake
from .subtype_pair import check_subtype_pair, subtype_inventory_bytes
from .runner import FullNetworkRunner, RunReceipt, TusGainProfile
from .mechanism import NetworkMechanismResult, NetworkState, four_network_exchange, four_network_exchange_raw
from .endpoints import cell_endpoints, decompose_cells, roster, summarize_cells
from .interval_support import interval_support
from .synaptic import DATA_SPLITS, SynapticEvent, SynapticEventTable, event_times_for_replay, load_synaptic_events, split_synaptic_events, summarize_synaptic_events
from .replay import (CurrentWaveform, CurrentReplay, CurrentDrive, load_current_waveform,
                     make_synthetic_waveform, replay_current, synthesize_events)
from .route_controls import run_bidirectional_route_control, run_route_controls
from .body import BODY_SPLITS, BodyTrace, BodyTraceRecord, load_body_trace, split_body_trace, summarize_body_trace
from .mechanism_profiles import (
    MechanismHypothesis, MechanismPrediction, pc_inhibitory_release_loss,
    pc_inhibitory_release_loss_by_target,
    pc_loss_with_local_compensation, pc_loss_intrinsic_compensation_candidate,
    pc_loss_with_local_compensation_by_target,
    sca3_like_low_rate_irregularity_from_manifest, io_intrinsic_excitability_candidate,
)
from .tus_bidirectional import (
    AcousticCalibration, BidirectionalTUSRequest, BidirectionalTUSResult, CellTypeTransfer,
    evaluate_bidirectional_tus, network_correction_targets,
)
from .calibration_contract import (
    ParameterBound, contract_receipt, fitting_gate, pc_lcn_parameter_contract,
    validate_parameter_set,
)
from .golgi_contract import GolgiConnectionEvidence, golgi_connection_gate
from .projection_identity import (
    ProjectionIdentityRecord, projection_identity_gate, validate_replay_identity,
)
from .population_field_map import PopulationFieldRecord, population_field_map_gate
from .synaptic_timing import (
    ShortTermDepression, effective_event_weights, release_fractions, timing_receipt,
)
from .synaptic_replay import (
    CommonSynapticDrive, CommonSynapticTimeAxis, MultiChannelSynapticPlan,
    NativeMultiChannelSynapticPacket, build_common_synaptic_time_axis,
    common_axis_receipt, expand_multichannel_synaptic_plan,
    verify_common_delivery, verify_multichannel_delivery,
)
from .clamp_quality import (
    ClampQuality, require_clamp_quality, validate_clamp_quality_receipt,
)
from .truth_recovery import (
    TimingObservation, TimingFit, evaluate_timing_fit, fit_short_term_depression,
    split_timing_observations, timing_recovery_summary, waveform_charge_audit,
)
from .mechanistic_backend_adapter import (
    CANONICAL_CELL_TYPE_TO_POPULATION, CanonicalConductanceBinding,
    ConductancePacket, NetworkConductancePacket,
    build_canonical_conductance_binding, expand_binding_to_network_packet,
)
from .mechanistic_orchestrator import (
    MechanisticOrchestrationError, build_canonical_mechanistic_binding,
)
from .tus_route_catalog import (
    ROUTE_CATALOG, TUSRouteContract, audit_route_catalog,
    require_executable_route, route_catalog,
)
from .provenance_registry import SourceHashRegistry, SourceRecord, require_registered_source

__all__ = [
    "ConditionSpec",
    "FullNetworkManifest",
    "PathwaySpec",
    "PopulationSpec",
    "TUSSpec",
    "build_default_manifest",
    "ConditionRun",
    "assert_same_scaffold",
    "make_condition_run",
    "AcousticExposure",
    "MeasuredFieldPrior",
    "TransferOutput",
    "apply_transfer",
    "load_measured_field_prior",
    "pulse_overlap_fraction",
    "BehaviorMetrics",
    "BeamPolicy", "TrialSlot", "beam_plan", "freeze_beam_plan", "evaluate_beam", "read_schedule",
    "summarize_behavior",
    "FullNetworkRunner",
    "RunReceipt",
    "DiseaseProfile", "IntakeReview", "load_subtype_intake",
    "check_subtype_pair", "subtype_inventory_bytes",
    "TusGainProfile",
    "CurrentWaveform", "CurrentReplay", "CurrentDrive", "load_current_waveform",
    "make_synthetic_waveform", "replay_current", "synthesize_events",
    "NetworkState",
    "NetworkMechanismResult",
    "four_network_exchange",
    "four_network_exchange_raw",
    "cell_endpoints", "decompose_cells", "roster", "summarize_cells",
    "interval_support",
    "SynapticEvent",
    "SynapticEventTable",
    "load_synaptic_events",
    "summarize_synaptic_events",
    "event_times_for_replay",
    "split_synaptic_events",
    "DATA_SPLITS",
    "run_route_controls",
    "run_bidirectional_route_control",
    "BodyTrace",
    "BodyTraceRecord",
    "load_body_trace",
    "summarize_body_trace",
    "split_body_trace",
    "BODY_SPLITS",
    "MechanismHypothesis", "MechanismPrediction", "pc_inhibitory_release_loss",
    "pc_inhibitory_release_loss_by_target", "pc_loss_with_local_compensation",
    "pc_loss_with_local_compensation_by_target", "pc_loss_intrinsic_compensation_candidate",
    "sca3_like_low_rate_irregularity_from_manifest", "io_intrinsic_excitability_candidate",
    "AcousticCalibration", "BidirectionalTUSRequest", "BidirectionalTUSResult", "CellTypeTransfer",
    "evaluate_bidirectional_tus", "network_correction_targets",
    "ParameterBound", "contract_receipt", "fitting_gate",
    "pc_lcn_parameter_contract", "validate_parameter_set",
    "GolgiConnectionEvidence", "golgi_connection_gate",
    "ProjectionIdentityRecord", "projection_identity_gate", "validate_replay_identity",
    "PopulationFieldRecord", "population_field_map_gate",
    "ShortTermDepression", "effective_event_weights", "release_fractions", "timing_receipt",
    "CommonSynapticTimeAxis", "build_common_synaptic_time_axis", "common_axis_receipt",
    "CommonSynapticDrive", "MultiChannelSynapticPlan", "verify_common_delivery",
    "NativeMultiChannelSynapticPacket", "expand_multichannel_synaptic_plan",
    "verify_multichannel_delivery",
    "ClampQuality", "require_clamp_quality", "validate_clamp_quality_receipt",
    "TimingObservation", "TimingFit", "evaluate_timing_fit",
    "fit_short_term_depression", "split_timing_observations",
    "timing_recovery_summary", "waveform_charge_audit",
    "CANONICAL_CELL_TYPE_TO_POPULATION", "CanonicalConductanceBinding",
    "ConductancePacket", "NetworkConductancePacket",
    "build_canonical_conductance_binding", "expand_binding_to_network_packet",
    "MechanisticOrchestrationError", "build_canonical_mechanistic_binding",
    "ROUTE_CATALOG", "TUSRouteContract", "audit_route_catalog",
    "require_executable_route", "route_catalog",
    "SourceHashRegistry", "SourceRecord", "require_registered_source",
]
