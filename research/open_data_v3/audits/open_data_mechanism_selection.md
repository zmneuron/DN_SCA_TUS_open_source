# Open-data DN-TUS mechanism selection

Date: 2026-07-28

| Mechanism | Open-data support | Decision | Required ablation |
|---|---|---|---|
| `direct_fast_excitation` | weak_cross_region_only | retain_for_sensitivity_only | `fast_mechano_excitation_off` |
| `potassium_ahp_adaptation` | moderate_prior_only | retain_as_leading_biphasic_hypothesis | `potassium_us_off` |
| `slow_tonic_gaba` | moderate_expression_prior_only | retain_as_suppression_competitor | `tonic_gaba_off` |
| `sensory_mediated_modulation` | required_confound_branch | retain_as_mandatory_competing_explanation | `sensory_all_off` |

No retained mechanism is considered identified. All four remain competing, hypothesis-only explanations.
Executable mechanism/sensory preflight contracts passed: 6/6.

Formal DN subtype ultrasound counts remain zero and candidate promotion remains blocked.
