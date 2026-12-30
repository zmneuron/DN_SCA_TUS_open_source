"""Auditable disease-mechanism candidates for the PC--lateral-nucleus circuit.

The canonical manifest is deliberately neutral.  This module constructs named
*engineering hypotheses* from pathway factors and optional intrinsic factors.
It never activates a profile in the manifest and never labels a synthetic
profile as a diagnosed SCA subtype.  Factors are converted to the absolute
peak conductances required by :class:`DiseaseProfile` after reading the
manifest, so a profile cannot silently drift when the scaffold changes.

The first candidate is the user's proposed axis: reduced Purkinje inhibitory
drive to lateral-nucleus excitatory, local inhibitory and nucleo-olivary cells.
The accompanying prediction table is intentionally directional and falsifiable
only after cell-identity-resolved recordings are available.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from typing import Mapping

from .disease import DiseaseProfile
from .spec import FullNetworkManifest


PC_TO_LCN = {
    "purkinje_to_dn_excitatory_glutamatergic": "PC → Lat_E inhibitory",
    "purkinje_to_dn_inhibitory_local": "PC → Lat_I_local inhibitory",
    "purkinje_to_dn_inhibitory_nucleo_olivary": "PC → Lat_I_NO inhibitory",
}

LOCAL_FEEDBACK = {
    "dn_excitatory_to_inhibitory_local": "Lat_E → Lat_I_local excitatory",
    "dn_inhibitory_local_to_excitatory": "Lat_I_local → Lat_E inhibitory",
    "dn_excitatory_to_inhibitory_nucleo_olivary": "Lat_E → Lat_I_NO excitatory",
    "dn_inhibitory_nucleo_olivary_to_io": "Lat_I_NO → IO inhibitory",
}


@dataclass(frozen=True)
class MechanismPrediction:
    population: str
    metric: str
    predicted_direction: str
    rationale: str
    discriminating_measurement: str


@dataclass(frozen=True)
class MechanismHypothesis:
    """A non-activated, named candidate disease mechanism."""

    name: str
    description: str
    pathway_factors: Mapping[str, float]
    intrinsic_overrides: Mapping[str, Mapping[str, float]]
    evidence_label: str = "engineering_hypothesis"
    parameter_status: str = "sweep_anchor_not_data_fitted"
    predictions: tuple[MechanismPrediction, ...] = ()

    def to_profile(self, manifest: FullNetworkManifest) -> DiseaseProfile:
        """Convert relative pathway factors into an auditable profile.

        ``DiseaseProfile`` stores absolute conductances because that is the
        backend contract.  The conversion is performed against the current
        manifest and rejects unknown paths, inactive paths, and invalid factors.
        """

        by_name = {p.backend_name: p for p in manifest.pathways}
        overrides: dict[str, float] = {}
        for path, factor in self.pathway_factors.items():
            if path not in by_name:
                raise ValueError(f"unknown pathway in mechanism hypothesis: {path}")
            if isinstance(factor, bool) or not isfinite(float(factor)) or not 0 <= float(factor) <= 2:
                raise ValueError(f"pathway factor must be in [0,2]: {path}")
            spec = by_name[path]
            if spec.peak_nS is None:
                raise ValueError(f"pathway has no reference peak conductance: {path}")
            if spec.sign == "inactive" and float(factor) != 0:
                raise ValueError(f"inactive pathway cannot be changed: {path}")
            overrides[path] = float(spec.peak_nS) * float(factor)
        if not overrides and not self.intrinsic_overrides:
            raise ValueError("mechanism hypothesis has no perturbation")
        return DiseaseProfile(
            self.name,
            overrides,
            "hypothesis",
            self.intrinsic_overrides or {},
        ).snapshot(manifest)

    def receipt(self) -> dict[str, object]:
        return {
            "schema": "lcn-mechanism-hypothesis/1",
            **asdict(self),
            "activated_automatically": False,
            "biological_validation": False,
            "animal_count": 0,
            "real_samples": 0,
        }


def _pc_loss_predictions() -> tuple[MechanismPrediction, ...]:
    return (
        MechanismPrediction(
            "Lat_E_L", "firing_rate_hz", "increase under PC-loss-only",
            "less inhibitory conductance releases the glutamatergic principal population",
            "identified Lat_E cell firing plus PC-evoked IPSC charge",
        ),
        MechanismPrediction(
            "Lat_E_L", "isi_cv", "undetermined",
            "PC event timing, MF drive and intrinsic excitability can change CV in opposite directions",
            "same-cell spike train with PC/MF event timestamps",
        ),
        MechanismPrediction(
            "Lat_I_local_L", "firing_rate_hz", "increase if Lat_E→Lat_I feedback dominates",
            "local inhibitory cells receive excitatory feedback from Lat_E, while PC also inhibits them",
            "Lat_E and Lat_I_local paired recordings with optogenetic pathway isolation",
        ),
        MechanismPrediction(
            "Lat_I_NO_L", "firing_rate_hz", "increase under the static PC-loss candidate",
            "Lat_E excitation and reduced PC inhibition both drive the nucleo-olivary population",
            "retrograde identity plus Lat_I_NO→IO IPSC and firing measurements",
        ),
        MechanismPrediction(
            "IO_L", "firing_rate_hz", "decrease if Lat_I_NO→IO inhibition is effective",
            "stronger nucleo-olivary output suppresses IO, reducing IO collateral excitation",
            "IO firing and Lat_I_NO-triggered IPSC under pathway blockade",
        ),
    )


def _validate_pc_factor(value: float, name: str) -> float:
    if isinstance(value, bool) or not isfinite(float(value)) or not 0 <= float(value) <= 1:
        raise ValueError(f"{name} must be finite and within [0,1]")
    return float(value)


def pc_inhibitory_release_loss_by_target(
    *, lat_e_factor: float, lat_i_local_factor: float, lat_i_no_factor: float,
) -> MechanismHypothesis:
    """Build the PC-loss candidate with three independently declared factors.

    The factors are engineering hypotheses only.  They remain separate because
    PC-evoked inhibition differs across deep-nucleus cell classes and the
    available literature does not provide an age- and subtype-matched joint
    LCN calibration.  No biological default is supplied.
    """

    factors = {
        "purkinje_to_dn_excitatory_glutamatergic": _validate_pc_factor(
            lat_e_factor, "lat_e_factor"
        ),
        "purkinje_to_dn_inhibitory_local": _validate_pc_factor(
            lat_i_local_factor, "lat_i_local_factor"
        ),
        "purkinje_to_dn_inhibitory_nucleo_olivary": _validate_pc_factor(
            lat_i_no_factor, "lat_i_no_factor"
        ),
    }
    return MechanismHypothesis(
        name="pc_inhibitory_release_loss_by_target_candidate",
        description=(
            "Reduced effective Purkinje inhibitory drive with independent Lat_E, "
            "Lat_I_local and Lat_I_NO factors. All other pathways are held at "
            "the healthy scaffold. This remains a hypothesis-only factorization."
        ),
        pathway_factors=factors,
        intrinsic_overrides={},
        parameter_status="independent_hypothesis_factors_no_SCA_fit",
        predictions=_pc_loss_predictions(),
    )


def pc_inhibitory_release_loss(*, factor: float) -> MechanismHypothesis:
    """Compatibility wrapper for the historical shared-factor fixture.

    The wrapper remains for reproducibility of archived engineering receipts.
    New calibration code must call :func:`pc_inhibitory_release_loss_by_target`
    and provide all three factors explicitly.
    """

    value = _validate_pc_factor(factor, "PC inhibitory release-loss factor")
    independent = pc_inhibitory_release_loss_by_target(
        lat_e_factor=value, lat_i_local_factor=value, lat_i_no_factor=value,
    )
    return MechanismHypothesis(
        name="pc_inhibitory_release_loss_candidate",
        description=(
            "Historical shared-factor compatibility fixture. Reduced effective "
            "Purkinje inhibitory drive to all three LCN classes using one factor."
        ),
        pathway_factors=independent.pathway_factors,
        intrinsic_overrides={},
        parameter_status="shared_factor_compatibility_fixture_no_SCA_fit",
        predictions=independent.predictions,
    )


def pc_loss_with_local_compensation(
    *, pc_factor: float, local_inhibitory_factor: float
) -> MechanismHypothesis:
    """PC-loss candidate with a separate local-inhibition compensation axis."""

    if (
        isinstance(local_inhibitory_factor, bool)
        or not isfinite(float(local_inhibitory_factor))
        or not 0 <= float(local_inhibitory_factor) <= 2
    ):
        raise ValueError("local inhibitory factor must be finite and within [0,2]")
    base = dict(pc_inhibitory_release_loss(factor=pc_factor).pathway_factors)
    base["dn_inhibitory_local_to_excitatory"] = float(local_inhibitory_factor)
    return MechanismHypothesis(
        name="pc_inhibitory_release_loss_local_compensation",
        description=(
            "PC inhibitory drive is reduced while the Lat_I_local→Lat_E "
            "synaptic weight is independently increased as a compensatory hypothesis."
        ),
        pathway_factors=base,
        intrinsic_overrides={},
        parameter_status="shared_factor_compatibility_fixture_with_local_compensation_no_SCA_fit",
        predictions=_pc_loss_predictions(),
    )


def pc_loss_with_local_compensation_by_target(
    *,
    lat_e_factor: float,
    lat_i_local_factor: float,
    lat_i_no_factor: float,
    local_inhibitory_factor: float,
) -> MechanismHypothesis:
    """Independent PC factors plus an independently scaled local feedback axis."""

    if (
        isinstance(local_inhibitory_factor, bool)
        or not isfinite(float(local_inhibitory_factor))
        or not 0 <= float(local_inhibitory_factor) <= 2
    ):
        raise ValueError("local inhibitory factor must be finite and within [0,2]")
    independent = pc_inhibitory_release_loss_by_target(
        lat_e_factor=lat_e_factor,
        lat_i_local_factor=lat_i_local_factor,
        lat_i_no_factor=lat_i_no_factor,
    )
    factors = dict(independent.pathway_factors)
    factors["dn_inhibitory_local_to_excitatory"] = float(local_inhibitory_factor)
    return MechanismHypothesis(
        name="pc_inhibitory_release_loss_by_target_local_compensation",
        description=(
            "Independent PC-to-LCN factors with a separate local inhibitory "
            "feedback compensation axis. All values remain hypothesis-only."
        ),
        pathway_factors=factors,
        intrinsic_overrides={},
        parameter_status="independent_hypothesis_factors_with_local_compensation_no_SCA_fit",
        predictions=independent.predictions,
    )


def pc_loss_intrinsic_compensation_candidate(
    manifest: FullNetworkManifest,
    *,
    pc_factor: float = 0.80,
    lat_e_bias_factor: float = 0.90,
    local_inhibitory_factor: float = 1.10,
) -> MechanismHypothesis:
    """Build the current constrained engineering candidate.

    The candidate combines a *partial* loss of effective PC inhibition, a
    modest reduction of Lat_E intrinsic drive, and a separately adjustable
    local inhibitory feedback term.  The three axes are kept explicit because
    the direction of PC disinhibition alone is incompatible with every public
    ataxia signature.  The defaults are a reproducibility anchor chosen inside
    the predeclared engineering domains, not a fitted SCA subtype or a dose.

    ``van der Heijden et al.`` (eLife 2024, DOI 10.7554/eLife.91483) shows that
    disease-related cerebellar-nuclei signatures can change rate and regularity
    together or separately, while Husson et al. (J Neurosci 2014, DOI
    10.1523/JNEUROSCI.0401-14.2014) requires PC and local CN inhibition to be
    represented separately.  The values therefore remain a hypothesis until
    age- and subtype-matched PC-evoked IPSC, local IPSC, F-I and spontaneous
    spike data are fitted with animal-level holdout.
    """

    values = (pc_factor, lat_e_bias_factor, local_inhibitory_factor)
    if any(isinstance(value, bool) or not isfinite(float(value)) for value in values):
        raise ValueError("candidate parameters must be finite numeric values")
    if not 0 <= float(pc_factor) <= 1:
        raise ValueError("pc_factor must be in [0,1]")
    if not 0 < float(lat_e_bias_factor) <= 2:
        raise ValueError("lat_e_bias_factor must be in (0,2]")
    if not 0 <= float(local_inhibitory_factor) <= 2:
        raise ValueError("local_inhibitory_factor must be in [0,2]")
    by_name = {path.backend_name: path for path in manifest.pathways}
    required = set(PC_TO_LCN) | {"dn_inhibitory_local_to_excitatory"}
    missing = required - set(by_name)
    if missing:
        raise ValueError(f"manifest lacks candidate pathways: {sorted(missing)}")
    import json
    from .backend.neural import HERE
    params = json.loads((HERE / "neural_parameters.json").read_text(encoding="utf-8"))
    baseline_bias = float(params["populations"]["Lat_E_L"][7])
    return MechanismHypothesis(
        name="pc_loss_intrinsic_compensation_candidate",
        description=(
            "Partial PC inhibitory release loss with a modest Lat_E intrinsic "
            "drive reduction and independently scaled local inhibitory feedback. "
            "This is a regularity-oriented engineering competitor, not a named SCA subtype."
        ),
        pathway_factors={
            **{name: float(pc_factor) for name in PC_TO_LCN},
            "dn_inhibitory_local_to_excitatory": float(local_inhibitory_factor),
        },
        intrinsic_overrides={"Lat_E_L": {"bias_pA": baseline_bias * float(lat_e_bias_factor)}},
        predictions=(
            MechanismPrediction(
                "Lat_E_L", "firing_rate_hz", "small change or modest increase",
                "PC disinhibition and reduced intrinsic drive oppose each other",
                "same-age identified Lat_E cell rate with PC/MF input held fixed",
            ),
            MechanismPrediction(
                "Lat_E_L", "cv2", "lower under a regularity-oriented competitor",
                "this profile deliberately tests a regularity-oriented competitor; public ataxia CN data do not establish its direction for this subtype",
                "animal-level CV2 and rhythmicity with cell identity preserved",
            ),
            MechanismPrediction(
                "Lat_I_local_L", "firing_rate_hz", "increase if Lat_E feedback dominates",
                "reduced PC inhibition and stronger Lat_E→Lat_I feedback act in the same direction",
                "identified local inhibitory rate plus Lat_I_local→Lat_E IPSC",
            ),
        ),
    )


def sca3_like_low_rate_irregularity(*, pc_factor: float, lat_e_bias_factor: float) -> MechanismHypothesis:
    """A competing profile matching the direction of the published SCA3 readout.

    This is a deliberately labelled engineering competitor, not a SCA3
    parameterization.  It combines a mild PC pathway reduction with a reduced
    Lat_E bias.  The latter is a placeholder for intrinsic, degenerative or
    upstream changes that must be measured in the chosen SCA line.
    """

    if isinstance(lat_e_bias_factor, bool) or not isfinite(float(lat_e_bias_factor)) or not 0 < float(lat_e_bias_factor) <= 2:
        raise ValueError("Lat_E bias factor must be in (0,2]")
    # A manifest is required to resolve the registered intrinsic baseline.
    # Keep this convenience function fail-closed instead of guessing a bias.
    raise ValueError("pass a manifest to sca3_like_low_rate_irregularity_from_manifest; no automatic SCA3 mapping")


def sca3_like_low_rate_irregularity_from_manifest(
    manifest: FullNetworkManifest, *, pc_factor: float, lat_e_bias_factor: float
) -> MechanismHypothesis:
    """Construct the low-rate competitor from the registered backend bias.

    The returned profile remains a hypothesis.  It is provided to force the
    model to confront the published SCA3 direction rather than silently
    equating disinhibition with every SCA phenotype.
    """

    if isinstance(lat_e_bias_factor, bool) or not isfinite(float(lat_e_bias_factor)) or not 0 < float(lat_e_bias_factor) <= 2:
        raise ValueError("Lat_E bias factor must be in (0,2]")
    from .backend.neural import HERE
    import json

    params = json.loads((HERE / "neural_parameters.json").read_text(encoding="utf-8"))
    bias = float(params["populations"]["Lat_E_L"][7])
    return MechanismHypothesis(
        name="low_rate_irregularity_competitor",
        description=(
            "A non-SCA3-labelled competitor combining mild PC inhibitory loss "
            "with reduced Lat_E intrinsic bias, used only to test identifiability."
        ),
        pathway_factors={name: float(pc_factor) for name in PC_TO_LCN},
        intrinsic_overrides={"Lat_E_L": {"bias_pA": bias * float(lat_e_bias_factor)}},
        predictions=(
            MechanismPrediction("Lat_E_L", "firing_rate_hz", "decrease", "reduced intrinsic drive", "cell-attached rate"),
            MechanismPrediction("Lat_E_L", "isi_cv", "increase is expected but not guaranteed", "noise and input timing are unmodelled in the static profile", "long held-out spike train"),
        ),
    )


def io_intrinsic_excitability_candidate(
    manifest: FullNetworkManifest, *, io_bias_factor: float
) -> MechanismHypothesis:
    """Build an IO-intrinsic competitor without activating a disease profile.

    SCA1 knock-in brainstem-slice recordings reported increased inferior-olive
    intrinsic excitability and a reduced afterhyperpolarization (Wang et al.,
    2024, DOI 10.1093/hmg/ddae146).  The study is not an SCA3 or lateral
    nucleus experiment, so this function deliberately exposes only a bounded
    engineering bias axis.  It must remain a named hypothesis until the chosen
    SCA subtype and the relevant IO/LCN recordings are available.
    """
    if "IO_L" not in manifest.population_counts:
        raise ValueError("manifest lacks IO_L for the intrinsic competitor")
    if isinstance(io_bias_factor, bool) or not isfinite(float(io_bias_factor)):
        raise ValueError("IO bias factor must be finite")
    if not 0 < float(io_bias_factor) <= 2:
        raise ValueError("IO bias factor must be in (0,2]")
    import json
    from .backend.neural import HERE

    params = json.loads((HERE / "neural_parameters.json").read_text(encoding="utf-8"))
    baseline_bias = float(params["populations"]["IO_L"][7])
    return MechanismHypothesis(
        name="io_intrinsic_excitability_candidate",
        description=(
            "A bounded inferior-olive intrinsic-bias competitor motivated by "
            "SCA1 slice evidence. It is not an SCA3 profile and does not alter "
            "Purkinje or lateral-nucleus synaptic weights."
        ),
        pathway_factors={},
        intrinsic_overrides={"IO_L": {"bias_pA": baseline_bias * float(io_bias_factor)}},
        predictions=(
            MechanismPrediction(
                "IO_L", "firing_rate_hz", "increase with higher intrinsic bias",
                "the candidate changes IO intrinsic drive while all registered synaptic paths are held fixed",
                "identified IO F-I, AHP and spontaneous spike recordings",
            ),
            MechanismPrediction(
                "Lat_E_L", "firing_rate_hz", "indirect and undetermined",
                "IO collateral excitation can oppose or reinforce PC and MF effects",
                "paired IO and Lat_E recordings with IO collateral isolation",
            ),
        ),
    )

