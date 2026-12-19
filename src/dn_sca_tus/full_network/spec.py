from __future__ import annotations

"""Evidence-labelled manifest for the complete closed-loop network.

The manifest is deliberately separate from the legacy BSB/NEST configuration.
It fixes one graph for all conditions and makes disease, ultrasound and
behavior routes explicit.  Counts marked ``engineering`` are executable
reduced-network counts, not claims about the number of cells in a mouse.
"""

from dataclasses import dataclass, field
import math
from typing import Mapping, Tuple


EVIDENCE_TIERS = {"direct", "literature", "public-neighbor", "engineering", "hypothesis", "pending"}
CONDITIONS = {"H_sham", "H_TUS", "D_sham", "D_TUS"}
TUS_ROUTES = {"sham", "direct_lcn", "sensory_auditory", "off_focus"}
SIGNS = {"excitatory", "inhibitory", "modulatory", "encoder"}


@dataclass(frozen=True)
class PopulationSpec:
    name: str
    region: str
    cell_class: str
    count: int
    equation: str
    evidence_tier: str = "engineering"
    source_status: str = "engineering_reduced_count"

    def validate(self) -> None:
        if not self.name or not self.region or not self.cell_class or not self.equation:
            raise ValueError("population identity fields are required")
        if self.count <= 0:
            raise ValueError(f"population {self.name} must have a positive count")
        if self.evidence_tier not in EVIDENCE_TIERS:
            raise ValueError(f"unknown population evidence tier: {self.evidence_tier}")


@dataclass(frozen=True)
class PathwaySpec:
    name: str
    source: str
    target: str
    sign: str
    rule: str
    edge_count: int | None = None
    delay_ms: float | None = None
    evidence_tier: str = "engineering"
    source_status: str = "engineering_reduced_network"

    def validate(self, populations: Mapping[str, PopulationSpec]) -> None:
        if self.source not in populations or self.target not in populations:
            raise ValueError(f"pathway {self.name} references an unknown population")
        if self.sign not in SIGNS:
            raise ValueError(f"unknown pathway sign: {self.sign}")
        if not self.rule:
            raise ValueError(f"pathway {self.name} requires a connection rule")
        if self.edge_count is not None and self.edge_count < 0:
            raise ValueError(f"pathway {self.name} has a negative edge count")
        if self.delay_ms is not None and self.delay_ms < 0:
            raise ValueError(f"pathway {self.name} has a negative delay")
        if self.evidence_tier not in EVIDENCE_TIERS:
            raise ValueError(f"unknown pathway evidence tier: {self.evidence_tier}")


@dataclass(frozen=True)
class TUSSpec:
    route: str
    carrier_frequency_khz: float | None
    pressure_pa: float | None
    pulse_repetition_hz: float | None
    duty_cycle: float | None
    target_populations: Tuple[str, ...] = ()
    mechanism: str = "none"
    evidence_tier: str = "pending"

    def validate(self, populations: Mapping[str, PopulationSpec]) -> None:
        if self.route not in TUS_ROUTES:
            raise ValueError(f"unknown TUS route: {self.route}")
        for target in self.target_populations:
            if target not in populations:
                raise ValueError(f"TUS route {self.route} references unknown target {target}")
        numeric = (self.carrier_frequency_khz, self.pressure_pa, self.pulse_repetition_hz, self.duty_cycle)
        if self.route == "sham":
            return
        if any(value is None for value in numeric):
            if self.evidence_tier not in {"pending", "hypothesis"}:
                raise ValueError(f"non-sham TUS route {self.route} requires protocol values")
            return
        if any(value <= 0 for value in numeric[:3]) or not 0 < numeric[3] <= 1:
            raise ValueError(f"invalid TUS protocol for route {self.route}")
        if self.evidence_tier not in EVIDENCE_TIERS:
            raise ValueError(f"unknown TUS evidence tier: {self.evidence_tier}")


@dataclass(frozen=True)
class ConditionSpec:
    name: str
    disease_profile: str
    tus_route: str
    parameter_overrides: Mapping[str, float] = field(default_factory=dict)
    evidence_status: str = "engineering_only"

    def validate(self) -> None:
        if self.name not in CONDITIONS:
            raise ValueError(f"unknown condition: {self.name}")
        if self.tus_route not in TUS_ROUTES:
            raise ValueError(f"unknown condition TUS route: {self.tus_route}")
        if self.name.startswith("H_") and self.disease_profile != "healthy":
            raise ValueError("healthy conditions must use the healthy disease profile")
        if self.name.startswith("D_") and not self.disease_profile:
            raise ValueError("disease conditions require an explicit disease profile")
        for key, value in self.parameter_overrides.items():
            if not key or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError("condition overrides must be named finite scalar values")


@dataclass(frozen=True)
class FullNetworkManifest:
    model_id: str
    version: str
    populations: Tuple[PopulationSpec, ...]
    pathways: Tuple[PathwaySpec, ...]
    tus_routes: Tuple[TUSSpec, ...]
    conditions: Tuple[ConditionSpec, ...]
    dt_ms: float = 0.1
    seed: int = 20261219
    scale_factor: float = 1.0

    def validate(self) -> None:
        if not self.model_id or not self.version:
            raise ValueError("model_id and version are required")
        if self.dt_ms <= 0 or self.scale_factor <= 0:
            raise ValueError("dt_ms and scale_factor must be positive")
        populations = {population.name: population for population in self.populations}
        if len(populations) != len(self.populations):
            raise ValueError("population names must be unique")
        for population in self.populations:
            population.validate()
        for pathway in self.pathways:
            pathway.validate(populations)
        routes = {route.route: route for route in self.tus_routes}
        if set(routes) != TUS_ROUTES:
            raise ValueError("manifest must define sham, direct_lcn, sensory_auditory and off_focus TUS routes")
        for route in self.tus_routes:
            route.validate(populations)
        conditions = {condition.name: condition for condition in self.conditions}
        if set(conditions) != CONDITIONS:
            raise ValueError("manifest must define H_sham, H_TUS, D_sham and D_TUS")
        for condition in self.conditions:
            condition.validate()
        if conditions["H_sham"].tus_route != "sham" or conditions["D_sham"].tus_route != "sham":
            raise ValueError("sham conditions must use the sham TUS route")
        if conditions["H_TUS"].tus_route == "sham" or conditions["D_TUS"].tus_route == "sham":
            raise ValueError("TUS conditions must use a non-sham TUS route")

    @property
    def population_counts(self) -> Mapping[str, int]:
        return {population.name: population.count for population in self.populations}

    @property
    def total_cells(self) -> int:
        return sum(population.count for population in self.populations)

    @property
    def registered_core_edges(self) -> int:
        return sum(pathway.edge_count or 0 for pathway in self.pathways if pathway.source_status == "registered_BSB_scaffold")


def build_default_manifest() -> FullNetworkManifest:
    """Build the reduced closed-loop network manifest.

    The 22 population counts are inherited from the existing healthy closed
    loop engineering implementation.  The six-cell-type LCN core and its
    registered BSB edge counts are retained exactly.  Added downstream and
    sensory paths remain engineering or hypothesis routes until independently
    calibrated.
    """

    populations = (
        PopulationSpec("MF_L", "mossy_fiber_input", "afferent_projection", 100, "phase_encoder", "engineering"),
        PopulationSpec("Granule_L", "cerebellar_cortex", "granule_cell", 1000, "AdEx", "engineering"),
        PopulationSpec("Golgi_L", "cerebellar_cortex", "Golgi_cell", 50, "AdEx", "engineering"),
        PopulationSpec("Basket_L", "cerebellar_cortex", "basket_cell", 36, "AdEx", "engineering"),
        PopulationSpec("Stellate_L", "cerebellar_cortex", "stellate_cell", 36, "AdEx", "engineering"),
        PopulationSpec("PC_L", "cerebellar_cortex", "Purkinje", 360, "AdEx", "engineering"),
        PopulationSpec("Lat_E_L", "lateral_nucleus", "glutamatergic_DN", 225, "AdEx", "engineering"),
        PopulationSpec("Lat_I_local_L", "lateral_nucleus", "local_GABA", 37, "AdEx", "engineering"),
        PopulationSpec("Lat_I_NO_L", "lateral_nucleus", "nucleo_olivary_GABA", 112, "AdEx", "engineering"),
        PopulationSpec("IO_L", "inferior_olive", "climbing_fiber_source", 112, "AdEx_Ca", "engineering"),
        PopulationSpec("IPN_L", "interposed_nucleus", "brainstem_interface", 12, "conductance_LIF", "engineering"),
        PopulationSpec("RF_BS", "brainstem", "reticulospinal", 16, "conductance_LIF", "engineering"),
        PopulationSpec("VL_R", "motor_thalamus", "thalamocortical", 64, "conductance_LIF", "engineering"),
        PopulationSpec("TRN_R", "thalamic_reticular", "inhibitory_thalamic", 16, "conductance_LIF", "engineering"),
        PopulationSpec("CFA_L23E_R", "motor_cortex", "corticocortical_E", 64, "conductance_LIF", "engineering"),
        PopulationSpec("CFA_L5ET_R", "motor_cortex", "corticospinal_E", 32, "conductance_LIF", "engineering"),
        PopulationSpec("CFA_L6CT_R", "motor_cortex", "corticothalamic_E", 32, "conductance_LIF", "engineering"),
        PopulationSpec("CFA_I_R", "motor_cortex", "cortical_I", 32, "conductance_LIF", "engineering"),
        PopulationSpec("SpIN", "spinal_cord", "premotor_interneuron", 64, "conductance_LIF", "engineering"),
        PopulationSpec("MN", "spinal_cord", "motor_neuron", 128, "conductance_LIF", "engineering"),
        PopulationSpec("Ia", "proprioception", "muscle_spindle_encoder", 32, "phase_encoder", "engineering"),
        PopulationSpec("Skin", "somatosensation", "cutaneous_encoder", 16, "phase_encoder", "engineering"),
    )

    core = (
        ("MF_PC", "MF_L", "PC_L", "excitatory", "registered_fixed_indegree", 12600),
        ("MF_DN_fast", "MF_L", "Lat_E_L", "excitatory", "registered_fixed_indegree", 1125),
        ("MF_DN_slow", "MF_L", "Lat_E_L", "excitatory", "registered_fixed_indegree", 1125),
        ("PC_DN_E", "PC_L", "Lat_E_L", "inhibitory", "registered_fixed_indegree", 11250),
        ("DN_I_local_E", "Lat_I_local_L", "Lat_E_L", "inhibitory", "registered_all_to_all_affinity", 1267),
        ("DN_E_I_local", "Lat_E_L", "Lat_I_local_L", "excitatory", "registered_all_to_all_affinity", 1681),
        ("IO_PC", "IO_L", "PC_L", "excitatory", "registered_fixed_indegree", 360),
        ("DN_I_NO_IO", "Lat_I_NO_L", "IO_L", "inhibitory", "registered_fixed_indegree", 672),
        ("PC_DN_I_NO", "PC_L", "Lat_I_NO_L", "inhibitory", "registered_fixed_indegree", 3920),
        ("DN_E_DN_I_NO", "Lat_E_L", "Lat_I_NO_L", "excitatory", "registered_all_to_all_affinity", 2588),
        ("DN_I_local_DN_I_local", "Lat_I_local_L", "Lat_I_local_L", "inhibitory", "registered_all_to_all_affinity", 177),
        ("DN_I_local_DN_I_NO", "Lat_I_local_L", "Lat_I_NO_L", "inhibitory", "registered_all_to_all_affinity", 391),
        ("DN_E_DN_E", "Lat_E_L", "Lat_E_L", "excitatory", "registered_voxel_intersection", 4050),
        ("IO_DN_E", "IO_L", "Lat_E_L", "excitatory", "registered_fixed_indegree", 2250),
        ("IO_DN_I_local", "IO_L", "Lat_I_local_L", "excitatory", "registered_fixed_indegree", 148),
        ("IO_DN_I_NO", "IO_L", "Lat_I_NO_L", "excitatory", "registered_fixed_indegree", 448),
        ("MF_DN_I_local", "MF_L", "Lat_I_local_L", "excitatory", "registered_fixed_indegree", 185),
        ("MF_DN_I_NO", "MF_L", "Lat_I_NO_L", "excitatory", "registered_fixed_indegree", 560),
        ("PC_DN_I_local", "PC_L", "Lat_I_local_L", "inhibitory", "registered_fixed_indegree", 1295),
        ("IO_IO", "IO_L", "IO_L", "modulatory", "registered_fixed_indegree", 448),
    )
    interface = (
        ("MF_Granule", "MF_L", "Granule_L", "excitatory", "fixed_indegree"),
        ("Golgi_Granule", "Golgi_L", "Granule_L", "inhibitory", "local_affinity"),
        ("Granule_PC", "Granule_L", "PC_L", "excitatory", "parallel_fiber_reduced"),
        ("Granule_Basket", "Granule_L", "Basket_L", "excitatory", "parallel_fiber_reduced"),
        ("Granule_Stellate", "Granule_L", "Stellate_L", "excitatory", "parallel_fiber_reduced"),
        ("Basket_PC", "Basket_L", "PC_L", "inhibitory", "local_affinity"),
        ("Stellate_PC", "Stellate_L", "PC_L", "inhibitory", "local_affinity"),
        ("Ia_MF", "Ia", "MF_L", "excitatory", "homonymous_fixed_indegree"),
        ("Skin_MF", "Skin", "MF_L", "excitatory", "limb_fixed_indegree"),
        ("Ia_IPN", "Ia", "IPN_L", "excitatory", "homonymous_fixed_indegree"),
        ("Skin_IPN", "Skin", "IPN_L", "excitatory", "limb_fixed_indegree"),
        ("DN_E_VL", "Lat_E_L", "VL_R", "modulatory", "candidate_projection"),
        ("IPN_VL", "IPN_L", "VL_R", "excitatory", "all_to_all_reduced"),
        ("VL_CFA_L23", "VL_R", "CFA_L23E_R", "excitatory", "all_to_all_reduced"),
        ("VL_CFA_L5", "VL_R", "CFA_L5ET_R", "excitatory", "all_to_all_reduced"),
        ("CFA_L23_L5", "CFA_L23E_R", "CFA_L5ET_R", "excitatory", "all_to_all_reduced"),
        ("CFA_L23_L6", "CFA_L23E_R", "CFA_L6CT_R", "excitatory", "all_to_all_reduced"),
        ("CFA_L6_VL", "CFA_L6CT_R", "VL_R", "modulatory", "all_to_all_reduced"),
        ("TRN_VL", "TRN_R", "VL_R", "inhibitory", "all_to_all_reduced"),
        ("CFA_I_L5", "CFA_I_R", "CFA_L5ET_R", "inhibitory", "all_to_all_reduced"),
        ("CFA_L23_I", "CFA_L23E_R", "CFA_I_R", "inhibitory", "all_to_all_reduced"),
        ("CFA_L6_TRN", "CFA_L6CT_R", "TRN_R", "excitatory", "all_to_all_reduced"),
        ("Skin_S1_CFA_L23", "Skin", "CFA_L23E_R", "excitatory", "sensory_proxy"),
        ("IPN_RF", "IPN_L", "RF_BS", "excitatory", "brainstem_projection_mask"),
        ("Skin_RF", "Skin", "RF_BS", "excitatory", "sensory_proxy"),
        ("CFA_L5_SpIN", "CFA_L5ET_R", "SpIN", "excitatory", "motor_projection_mask"),
        ("RF_SpIN", "RF_BS", "SpIN", "excitatory", "brainstem_projection_mask"),
        ("SpIN_MN", "SpIN", "MN", "excitatory", "limb_motor_pool"),
        ("Ia_SpIN", "Ia", "SpIN", "excitatory", "homonymous_fixed_indegree"),
        ("Skin_SpIN", "Skin", "SpIN", "excitatory", "limb_fixed_indegree"),
    )
    pathways = tuple(
        PathwaySpec(name, source, target, sign, rule, edge_count, evidence_tier="engineering",
                    source_status="registered_BSB_scaffold" if edge_count else "engineering_closed_loop")
        for name, source, target, sign, rule, edge_count in core
    ) + tuple(
        PathwaySpec(name, source, target, sign, rule, evidence_tier="engineering", source_status="engineering_closed_loop")
        for name, source, target, sign, rule in interface
    )
    routes = (
        TUSSpec("sham", None, None, None, None, (), "none", "direct"),
        TUSSpec("direct_lcn", 480.0, None, None, None, ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L"), "cell_type_transfer_pending", "pending"),
        TUSSpec("sensory_auditory", 480.0, None, None, None, ("MF_L", "IO_L"), "auditory_proxy_pending", "hypothesis"),
        TUSSpec("off_focus", 480.0, None, None, None, ("PC_L", "IO_L", "CFA_L23E_R"), "off_focus_exposure_pending", "pending"),
    )
    conditions = (
        ConditionSpec("H_sham", "healthy", "sham"),
        ConditionSpec("H_TUS", "healthy", "direct_lcn"),
        ConditionSpec("D_sham", "SCA_unspecified", "sham"),
        ConditionSpec("D_TUS", "SCA_unspecified", "direct_lcn"),
    )
    manifest = FullNetworkManifest("sca_lcn_tus_full_network", "0.1.0-rebuild", populations, pathways, routes, conditions)
    manifest.validate()
    return manifest
