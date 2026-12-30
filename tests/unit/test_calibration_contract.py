import pytest

from dn_sca_tus.full_network import (
    contract_receipt,
    fitting_gate,
    pc_lcn_parameter_contract,
    validate_parameter_set,
)


def test_parameter_contract_has_literature_basis_and_data_gate():
    rows = pc_lcn_parameter_contract()
    assert {row.name for row in rows} == {
        "pc_effective_inhibition_factor",
        "pc_short_term_depression_fraction",
        "local_inhibition_weight_factor",
        "intrinsic_bias_factor",
        "tus_signed_gain_pA_per_pa",
    }
    assert all(row.required_measurement for row in rows)
    assert "animal" in fitting_gate()["fit_unit"]
    assert contract_receipt()["schema"] == "pc-lcn-calibration-contract/1"


def test_pc_factor_is_bounded_by_healthy_and_complete_loss_endpoints():
    assert validate_parameter_set({"pc_effective_inhibition_factor": 0.0})["pc_effective_inhibition_factor"] == 0.0
    assert validate_parameter_set({"pc_effective_inhibition_factor": 1.0})["pc_effective_inhibition_factor"] == 1.0
    with pytest.raises(ValueError):
        validate_parameter_set({"pc_effective_inhibition_factor": 1.01})


def test_tus_gain_has_no_fabricated_upper_bound_but_requires_finite_value():
    assert validate_parameter_set({"tus_signed_gain_pA_per_pa": 1e6})["tus_signed_gain_pA_per_pa"] == 1e6
    with pytest.raises(ValueError):
        validate_parameter_set({"tus_signed_gain_pA_per_pa": float("inf")})

