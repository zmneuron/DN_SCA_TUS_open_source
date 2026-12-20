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
from .route_controls import run_route_controls
from .body import BODY_SPLITS, BodyTrace, BodyTraceRecord, load_body_trace, split_body_trace, summarize_body_trace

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
    "BodyTrace",
    "BodyTraceRecord",
    "load_body_trace",
    "summarize_body_trace",
    "split_body_trace",
    "BODY_SPLITS",
]
