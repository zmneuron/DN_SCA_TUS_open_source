from scripts.research.build_dn_tus_mechanism_identifiability import build_rows


def test_proxy_trends_never_identify_direct_dn_mechanism():
    dcn = {
        "trend_summary": [
            {"metric": "early_delta_hz", "median_spearman_rho": -0.6},
            {"metric": "late_delta_hz", "median_spearman_rho": -0.8},
            {"metric": "median_next_spike_latency_ms", "median_spearman_rho": 0.7},
        ]
    }
    routes = {"direct_cellular": {"ko_attenuation_fraction": 0.91}}
    priors = {
        "priors": [
            {
                "supported": {
                    key: {"nonzero_fraction": value}
                    for key, value in {
                        "Trpc6": 0.05,
                        "Kcnn2": 0.8,
                        "Kcnk10": 0.45,
                        "Gabra1": 0.88,
                        "Gabra2": 0.70,
                    }.items()
                }
            }
        ]
    }
    checks = {
        "ablation_enhancement_fast_at_least_50_percent": True,
        "ablation_biphasic_fast_at_least_50_percent": True,
        "ablation_biphasic_potassium_ahp_at_least_50_percent": True,
        "ablation_suppression_tonic_gaba_at_least_50_percent": True,
        "sensory_less_than_direct_enhancement": False,
        "sensory_less_than_direct_suppression": False,
        "sensory_less_than_direct_biphasic": False,
    }
    rows = build_rows(dcn, routes, priors, checks)
    assert rows
    assert all(row["identified_from_current_data"] is False for row in rows)
    assert all(row["absolute_dn_parameter_fit_allowed"] is False for row in rows)


def test_lcn_auditory_aggregate_adds_convergent_competitor_without_identification():
    dcn = {
        "trend_summary": [
            {"metric": "early_delta_hz", "median_spearman_rho": -0.6},
            {"metric": "late_delta_hz", "median_spearman_rho": -0.8},
            {"metric": "median_next_spike_latency_ms", "median_spearman_rho": 0.7},
        ]
    }
    routes = {"direct_cellular": {"ko_attenuation_fraction": 0.91}}
    priors = {"priors": [{"supported": {key: {"nonzero_fraction": 0.5} for key in ("Trpc6", "Kcnn2", "Kcnk10", "Gabra1", "Gabra2")}}]}
    checks = {
        "ablation_enhancement_fast_at_least_50_percent": True,
        "ablation_biphasic_fast_at_least_50_percent": True,
        "ablation_biphasic_potassium_ahp_at_least_50_percent": True,
        "ablation_suppression_tonic_gaba_at_least_50_percent": True,
        "sensory_less_than_direct_enhancement": False,
        "sensory_less_than_direct_suppression": False,
        "sensory_less_than_direct_biphasic": False,
    }
    lcn = {
        "data_availability": {"public_raw_eeg": False},
        "aggregate_observations": {
            "LCN_early_gamma_lateralization": True,
            "AUD_motor_lateralization_detected": False,
            "auditory_cortex_activation_during_LCN": True,
            "auditory_cortex_activation_during_AUD": True,
        },
    }
    rows = build_rows(dcn, routes, priors, checks, lcn)
    convergent = next(row for row in rows if row["mechanism_id"] == "convergent_target_bias_plus_sensory_drive")
    assert convergent["decision"] == "retain_as_leading_network_level_competitor"
    assert convergent["identified_from_current_data"] is False


def test_pc_cellular_evidence_strengthens_upstream_competitor_only():
    dcn = {
        "trend_summary": [
            {"metric": "early_delta_hz", "median_spearman_rho": -0.6},
            {"metric": "late_delta_hz", "median_spearman_rho": -0.8},
            {"metric": "median_next_spike_latency_ms", "median_spearman_rho": 0.7},
        ]
    }
    routes = {"direct_cellular": {"ko_attenuation_fraction": 0.91}}
    priors = {"priors": [{"supported": {key: {"nonzero_fraction": 0.5} for key in ("Trpc6", "Kcnn2", "Kcnk10", "Gabra1", "Gabra2")}}]}
    checks = {
        "ablation_enhancement_fast_at_least_50_percent": True,
        "ablation_biphasic_fast_at_least_50_percent": True,
        "ablation_biphasic_potassium_ahp_at_least_50_percent": True,
        "ablation_suppression_tonic_gaba_at_least_50_percent": True,
        "sensory_less_than_direct_enhancement": False,
        "sensory_less_than_direct_suppression": False,
        "sensory_less_than_direct_biphasic": False,
    }
    rows = build_rows(dcn, routes, priors, checks, None, {"evidence_status": "pc_cellular"})
    pc_route = next(row for row in rows if row["mechanism_id"] == "purkinje_synchrony_mediated_dn_inhibition")
    assert pc_route["decision"] == "retain_as_strong_required_upstream_competitor"
    assert pc_route["identified_from_current_data"] is False
    assert pc_route["absolute_dn_parameter_fit_allowed"] is False


def test_acoustic_and_disease_constraints_only_reduce_identifiability():
    dcn = {
        "trend_summary": [
            {"metric": "early_delta_hz", "median_spearman_rho": -0.6},
            {"metric": "late_delta_hz", "median_spearman_rho": -0.8},
            {"metric": "median_next_spike_latency_ms", "median_spearman_rho": 0.7},
        ]
    }
    routes = {"direct_cellular": {"ko_attenuation_fraction": 0.91}}
    priors = {"priors": [{"supported": {key: {"nonzero_fraction": 0.5} for key in ("Trpc6", "Kcnn2", "Kcnk10", "Gabra1", "Gabra2")}}]}
    checks = {
        "ablation_enhancement_fast_at_least_50_percent": True,
        "ablation_biphasic_fast_at_least_50_percent": True,
        "ablation_biphasic_potassium_ahp_at_least_50_percent": True,
        "ablation_suppression_tonic_gaba_at_least_50_percent": True,
        "sensory_less_than_direct_enhancement": False,
        "sensory_less_than_direct_suppression": False,
        "sensory_less_than_direct_biphasic": False,
    }
    rows = build_rows(dcn, routes, priors, checks, None, None, {"data_availability": {}}, {"dataset_id": "ataxia"})
    assert all(row["acoustic_dose_identified"] is False for row in rows)
    assert all(row["disease_state_generalization_allowed"] is False for row in rows)
    assert all(row["identified_from_current_data"] is False for row in rows)
