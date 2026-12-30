"""Predeclared parameter bounds and fitting gates for the PC--LCN model.

The bounds are a governance contract.  They do not create biological priors
where the literature has no quantitative measurement.  Every fitted value
must carry a source dataset, animal-level split and a held-out prediction.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from typing import Mapping


@dataclass(frozen=True)
class ParameterBound:
    name: str
    lower: float
    upper: float | None
    bound_basis: str
    required_measurement: str
    status: str = "pending_data"

    def validate(self, value: float) -> float:
        if (isinstance(value, bool) or not isfinite(float(value)) or float(value) < self.lower
                or self.upper is not None and float(value) > self.upper):
            raise ValueError(f"{self.name}={value!r} lies outside its predeclared bound")
        return float(value)


def pc_lcn_parameter_contract() -> tuple[ParameterBound, ...]:
    """Return bounds before looking at disease or TUS outcomes.

    ``pc_effective_inhibition_factor`` uses the complete PC-GABA-loss model as
    a mechanistic endpoint (van der Heijden et al., 2024, eLife 91483), while
    1.0 is the healthy reference.  It is not a claim that a particular SCA
    subtype occupies any point in this interval.  The other bounds are model
    domains and explicitly require data rather than literature transfer.
    """

    return (
        ParameterBound(
            "pc_effective_inhibition_factor", 0.0, 1.0,
            "healthy reference=1; complete PC GABA-loss endpoint=0; van der Heijden et al. 2024 DOI 10.7554/eLife.91483",
            "PC-evoked IPSC peak and charge in age/subtype-matched animals",
        ),
        ParameterBound(
            "pc_short_term_depression_fraction", 0.0, 1.0,
            "fractional synaptic depression is a unit interval; Telgkamp & Raman 2002 DOI 10.1523/JNEUROSCI.22-19-08447.2002 reports frequency-dependent depression",
            "paired PC stimulus trains at 10/50/100 Hz and recovery at 0.1/10 s",
        ),
        ParameterBound(
            "local_inhibition_weight_factor", 0.0, 2.0,
            "engineering domain only; Husson et al. 2014 DOI 10.1523/JNEUROSCI.0401-14.2014 requires a separate local inhibitory measurement",
            "Lat_I_local-evoked IPSC in identified Lat_E cells",
        ),
        ParameterBound(
            "intrinsic_bias_factor", 0.0, 2.0,
            "engineering domain only; Uusisaari et al. 2007 DOI 10.1152/jn.00974.2006 supports distinct E/I intrinsic properties but not this disease ratio",
            "cell-attached rate, F-I curve, input resistance and rebound in both DN classes",
        ),
        ParameterBound(
            "tus_signed_gain_pA_per_pa", 0.0, None,
            "no transferable quantitative DN value; estimate separately for each target population",
            "intracranial pressure, temperature, PRF/duty, cell response and sham/auditory controls",
        ),
    )


def validate_parameter_set(values: Mapping[str, float]) -> dict[str, float]:
    bounds = {row.name: row for row in pc_lcn_parameter_contract()}
    unknown = set(values) - set(bounds)
    if unknown:
        raise ValueError(f"unknown calibrated parameter: {sorted(unknown)}")
    return {name: bounds[name].validate(value) for name, value in values.items()}


def fitting_gate() -> dict[str, object]:
    return {
        "schema": "pc-lcn-fitting-gate/1",
        "fit_unit": "animal",
        "training_validation_split": "independent animals; no cell-level split across sets",
        "primary_readouts": ["firing_rate_hz", "isi_cv", "cv2", "long_pause_fraction"],
        "required_competitors": [
            "pc_inhibitory_release_loss",
            "mf_or_input_change",
            "intrinsic_change",
            "input_time_structure_change",
            "joint_change",
        ],
        "tus_holdout": "ultrasound group spontaneous readout is hidden until prediction is frozen",
        "promotion_rule": "promote only if the fitted profile predicts independent animal-level readouts and mechanism-specific perturbation",
        "biological_validation": False,
        "animal_count": 0,
        "real_samples": 0,
    }


def contract_receipt() -> dict[str, object]:
    return {
        "schema": "pc-lcn-calibration-contract/1",
        "parameters": [asdict(row) for row in pc_lcn_parameter_contract()],
        "fitting_gate": fitting_gate(),
    }

