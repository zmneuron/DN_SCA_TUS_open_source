# SCA state to DN-TUS normal V2 bridge requirements

Generated: 2026-07-31

## Current decision

State-dependent DN-TUS mechanism simulation is blocked. Existing disease-state hypotheses use one legacy DN inhibitory population, while the DN-TUS model requires independent DN_I_local and DN_I_NO populations.

## Failed bridge gates

- all_states_have_three_dn_classes: `False`
- all_states_have_subtype_parameter_contract: `False`
- all_states_support_protocol_cell_assets: `False`
- normal_dn_i_no_identity_prior_sufficient_for_bridge: `False`
- normal_dn_i_local_identity_sufficient_for_bridge: `False`
- disease_subtype_priors_available: `False`
- disease_joint_pc_dn_constraint_available: `False`
- normal_pc_dcn_dynamic_timing_compatibility: `False`
- normal_pc_dcn_signed_full_network_timing_compatibility: `False`
- normal_pc_dcn_connection_specificity: `False`
- zero_ultrasound_equivalence_all_states: `False`
- state_dependent_tus_mechanism_matrix_allowed: `False`
- state_dependent_tus_efficacy_testing_allowed: `False`

## Required model construction

- Create separate normal_v2-derived three-class disease scaffolds for regularized/rhythmic ataxia and pause-prone SCA1.
- Define DN_E, DN_I_local and DN_I_NO disease perturbations independently; do not split the legacy DN_I population by copying one parameter set.
- Pre-register disease perturbations from identity-resolved or cell-type-supported evidence before simulation.
- Demonstrate zero-ultrasound spike and state-metric equivalence to each intended disease hypothesis under paired seeds.
- Re-run state signature gates for rate, CV2, skewness, long-ISI/pause, burst and NO-to-IO feedback.
- Only after bridge gates pass, run non-optimizing enhancement/suppression/biphasic mechanism-direction matrices with direct, sensory and off-focus conditions.

## Minimum new evidence

- Identity-resolved disease data for the i1/ DN_I_NO candidate, including projection or physiology confirmation rather than a transcriptomic 'likely' annotation.
- A local inhibitory identity and disease response for DN_I_local; i2/i3 normal markers alone are not a unique anatomical mapping.
- Projection- or physiology-resolved SCA1 cerebellar-nuclei data that separates DN_E, DN_I_local and DN_I_NO; coarse animal-level transcript groups are insufficient.
- Disease-state PC, DN_E and inhibitory-subtype joint recordings or equivalent constraints on their coupling.
- Functional validation of the animal-level Gabrb2, Kcnn2 and Cacna1g trends before any channel or conductance parameter is fitted.

## Forbidden shortcuts

- Apply normal-v2 DN-TUS protocols directly to legacy single-DN_I disease scaffolds.
- Copy legacy DN_I parameters into both DN_I_local and DN_I_NO and call the bridge validated.
- Tune disease or ultrasound parameters against desired treatment direction.
- Interpret a mechanism-direction simulation as disease efficacy.
- Promote a formal DN-TUS candidate.

## Promotion boundary

Passing this bridge would allow only a non-optimizing, hypothesis-only state-dependent mechanism-direction matrix. It would not establish SCA efficacy, direct DN ultrasound causality, acoustic targeting, safety or candidate readiness.
