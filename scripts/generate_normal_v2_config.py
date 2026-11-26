from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "models/mainline/normal.yaml"
OUTPUT = ROOT / "models/mainline/normal_v2.yaml"


def inhibitory_constants(kind: str) -> dict:
    if kind == "nucleo_olivary":
        return {
            "A1": 176.358,
            "A2": 176.358,
            "C_m": 56.0,
            "E_L": -40.0,
            "E_rev1": 0,
            "E_rev2": -80,
            "I_e": 0.0,
            "V_m": -40.0,
            "V_reset": -55.0,
            "V_th": -39.0,
            "k_1": 0.041,
            "k_2": 0.044,
            "k_adap": 0.079,
            "lambda_0": 0.9,
            "t_ref": 3.0,
            "tau_V": 1.0,
            "tau_m": 56.0,
            "tau_syn1": 3.64,
            "tau_syn2": 1.14,
            "Ca_0": 0.05,
            "tau_Ca": 30.0,
            "k_Ca": 0.004,
            "E_Ca": 120.0,
            "g_VGCC": 6.5,
            "V_half": -20.0,
            "k_v": 7.0,
            "tau_m_VGCC": 2.0,
            "eta": 1.0,
            "beta_Ca": 2.0e-5,
            "g_AHP": 1.5,
            "Kd_Ca": 0.15,
            "E_K": -80.0,
        }
    return {
        "A1": 32.0,
        "A2": 20.0,
        "C_m": 45.0,
        "E_L": -70.0,
        "E_rev1": 0,
        "E_rev2": -80,
        "I_e": 70.0,
        "V_m": -70.0,
        "V_reset": -70.0,
        "V_th": -52.0,
        "k_1": 0.35,
        "k_2": 0.22,
        "k_adap": 0.55,
        "lambda_0": 0.7,
        "t_ref": 4.0,
        "tau_V": 1.2,
        "tau_m": 20.0,
        "tau_syn1": 1.2,
        "tau_syn2": 25.0,
        "Ca_0": 0.05,
        "tau_Ca": 30.0,
        "k_Ca": 0.004,
        "E_Ca": 120.0,
        "g_VGCC": 4.0,
        "V_half": -20.0,
        "k_v": 7.0,
        "tau_m_VGCC": 2.0,
        "eta": 1.0,
        "beta_Ca": 2.0e-5,
        "g_AHP": 2.0,
        "Kd_Ca": 0.15,
        "E_K": -80.0,
    }


def fixed(pre: str, post: str, indegree: int, *, pre_labels=None, post_labels=None) -> dict:
    payload = {
        "strategy": "bsb.connectivity.FixedIndegree",
        "indegree": indegree,
        "presynaptic": {"cell_types": [pre]},
        "postsynaptic": {"cell_types": [post]},
    }
    if pre_labels:
        payload["presynaptic"]["morphology_labels"] = list(pre_labels)
    if post_labels:
        payload["postsynaptic"]["morphology_labels"] = list(post_labels)
    return payload


def all_to_all(pre: str, post: str, affinity: float) -> dict:
    return {
        "strategy": "bsb.connectivity.AllToAll",
        "affinity": affinity,
        "presynaptic": {"cell_types": [pre]},
        "postsynaptic": {"cell_types": [post]},
    }


def synapse(weight: float, delay: float, receptor: int, *, u: float = 0.5, tau_rec: float = 50.0) -> dict:
    return {
        "synapses": [{
            "U": u,
            "delay": delay,
            "model": "tsodyks2_synapse",
            "receptor_type": receptor,
            "tau_fac": 0.0,
            "tau_rec": tau_rec,
            "weight": weight,
            "x": 1.0,
        }]
    }


def modernize_connection_model(value: dict) -> dict:
    """Translate the legacy BSB6 single-synapse shape to BSB7's list shape."""
    if "synapses" in value:
        return value
    if "synapse" in value:
        return {"synapses": [value["synapse"]]}
    return value


def recorder(cell_type: str, *, multimeter: bool = False, ca_only: bool = False) -> dict:
    if not multimeter:
        return {
            "delay": 0.1,
            "device": "spike_recorder",
            "targetting": {"cell_models": [cell_type], "strategy": "cell_model"},
        }
    properties = ["Ca_real"] if ca_only else ["V_m", "I_AHP", "I_tus_sonic", "I_VGCC", "I_Ca_tot", "I_syn"]
    units = ["dimensionless"] if ca_only else ["mV", "pA", "pA", "pA", "pA", "pA"]
    return {
        "delay": 0.1,
        "device": "multimeter",
        "properties": properties,
        "targetting": {"cell_models": [cell_type], "strategy": "cell_model"},
        "units": units,
    }


def build() -> dict:
    payload = yaml.safe_load(SOURCE.read_text(encoding="utf-8"))
    payload["name"] = "Dentate Nucleus Normal V2 Candidate"
    labels = payload["after_placement"]["label_microzones"]["cell_types"]
    labels.remove("dn_inhibitory_gabaergic")
    labels.extend(["dn_inhibitory_nucleo_olivary", "dn_inhibitory_local"])

    payload["cell_types"]["dn_excitatory_glutamatergic"]["spatial"].pop("density", None)
    payload["cell_types"]["dn_excitatory_glutamatergic"]["spatial"]["count"] = 225
    payload["cell_types"]["dn_excitatory_glutamatergic"]["spatial"]["radius"] = 5.0
    payload["cell_types"].pop("dn_inhibitory_gabaergic")
    payload["cell_types"]["dn_inhibitory_nucleo_olivary"] = {
        "plotting": {"display_name": "DN_I_NO"},
        "spatial": {"count": 112, "morphologies": ["dn_inhibitory_nucleo_olivary"], "radius": 4.0},
    }
    payload["cell_types"]["dn_inhibitory_local"] = {
        "plotting": {"display_name": "DN_I_local"},
        "spatial": {"count": 37, "morphologies": ["dn_inhibitory_local"], "radius": 4.0},
    }

    keep = {
        "dn_rim_excitatory_to_excitatory",
        "io_to_purkinje",
        "io_to_io",
        "mossy_fibers_to_dn_excitatory_glutamatergic",
        "mossy_fibers_to_dn_excitatory_glutamatergic_slow",
        "mossy_fibers_to_purkinje",
        "purkinje_to_dn_excitatory_glutamatergic",
        "io_to_dn_excitatory_glutamatergic",
    }
    connectivity = {key: value for key, value in payload["connectivity"].items() if key in keep}
    connectivity.update(
        {
            "mossy_fibers_to_dn_inhibitory_nucleo_olivary": fixed("mossy_fibers", "dn_inhibitory_nucleo_olivary", 5),
            "mossy_fibers_to_dn_inhibitory_local": fixed("mossy_fibers", "dn_inhibitory_local", 5),
            "purkinje_to_dn_inhibitory_nucleo_olivary": fixed("purkinje_cell", "dn_inhibitory_nucleo_olivary", 35, pre_labels=["axon"], post_labels=["dendrites"]),
            "purkinje_to_dn_inhibitory_local": fixed("purkinje_cell", "dn_inhibitory_local", 35, pre_labels=["axon"], post_labels=["dendrites"]),
            "io_to_dn_inhibitory_nucleo_olivary": fixed("io", "dn_inhibitory_nucleo_olivary", 4),
            "io_to_dn_inhibitory_local": fixed("io", "dn_inhibitory_local", 4),
            "dn_excitatory_to_inhibitory_local": all_to_all("dn_excitatory_glutamatergic", "dn_inhibitory_local", 0.2),
            "dn_excitatory_to_inhibitory_nucleo_olivary": all_to_all("dn_excitatory_glutamatergic", "dn_inhibitory_nucleo_olivary", 0.1),
            "dn_inhibitory_local_to_excitatory": all_to_all("dn_inhibitory_local", "dn_excitatory_glutamatergic", 0.15),
            "dn_inhibitory_local_to_local": all_to_all("dn_inhibitory_local", "dn_inhibitory_local", 0.12),
            "dn_inhibitory_local_to_nucleo_olivary": all_to_all("dn_inhibitory_local", "dn_inhibitory_nucleo_olivary", 0.1),
            "dn_inhibitory_nucleo_olivary_to_io": fixed("dn_inhibitory_nucleo_olivary", "io", 6, pre_labels=["axon"]),
        }
    )
    payload["connectivity"] = connectivity

    morphologies = [m for m in payload["morphologies"] if m.get("name") != "dn_inhibitory_gabaergic"]
    source = next(m for m in payload["morphologies"] if m.get("name") == "dn_inhibitory_gabaergic")
    for name in ("dn_inhibitory_nucleo_olivary", "dn_inhibitory_local"):
        clone = deepcopy(source)
        clone["name"] = name
        morphologies.append(clone)
    payload["morphologies"] = morphologies

    placement = payload["placement"]["dn_rim_placement"]["cell_types"]
    placement.remove("dn_inhibitory_gabaergic")
    placement.extend(["dn_inhibitory_nucleo_olivary", "dn_inhibitory_local"])

    sim = payload["simulations"]["nest_basal_activity"]
    sim["cell_models"]["io"]["constants"].update({"I_e": 590.4, "V_th": -39.9, "lambda_0": 0.21})
    sim["cell_models"].pop("dn_inhibitory_gabaergic")
    sim["cell_models"]["dn_inhibitory_nucleo_olivary"] = {
        "model": "eglif_cond_alpha_multisyn_ca",
        "constants": inhibitory_constants("nucleo_olivary"),
    }
    sim["cell_models"]["dn_inhibitory_local"] = {
        "model": "eglif_cond_alpha_multisyn_ca",
        "constants": inhibitory_constants("local"),
    }

    old_models = sim.get("tsodyks2_synapse_connection_models", sim.get("connection_models", {}))
    keep_models = {
        "dn_rim_excitatory_to_excitatory",
        "io_to_purkinje",
        "io_to_io",
        "mossy_fibers_to_dn_excitatory_glutamatergic",
        "mossy_fibers_to_dn_excitatory_glutamatergic_slow",
        "mossy_fibers_to_purkinje",
        "purkinje_to_dn_excitatory_glutamatergic",
        "io_to_dn_excitatory_glutamatergic",
    }
    models = {
        key: modernize_connection_model(value)
        for key, value in old_models.items()
        if key in keep_models
    }
    models.update(
        {
            "mossy_fibers_to_dn_inhibitory_nucleo_olivary": synapse(0.7, 1.5, 1, u=0.4, tau_rec=500.0),
            "mossy_fibers_to_dn_inhibitory_local": synapse(1.0, 1.5, 1, u=0.4, tau_rec=500.0),
            "purkinje_to_dn_inhibitory_nucleo_olivary": synapse(-0.15, 3.5, 2),
            "purkinje_to_dn_inhibitory_local": synapse(-0.02, 3.0, 2),
            "io_to_dn_inhibitory_nucleo_olivary": synapse(0.4, 4.0, 1, u=0.7, tau_rec=400.0),
            "io_to_dn_inhibitory_local": synapse(0.4, 4.0, 1, u=0.7, tau_rec=400.0),
            "dn_excitatory_to_inhibitory_local": synapse(0.3, 2.0, 1),
            "dn_excitatory_to_inhibitory_nucleo_olivary": synapse(0.2, 2.0, 1),
            "dn_inhibitory_local_to_excitatory": synapse(-0.05, 2.0, 2),
            "dn_inhibitory_local_to_local": synapse(-0.5, 2.0, 2, tau_rec=25.0),
            "dn_inhibitory_local_to_nucleo_olivary": synapse(-0.1, 2.0, 2),
            "dn_inhibitory_nucleo_olivary_to_io": synapse(-0.045, 3.0, 2),
        }
    )
    sim.pop("tsodyks2_synapse_connection_models", None)
    sim["connection_models"] = models

    devices = sim["devices"]
    for key in list(devices):
        if key.startswith("dn_i_"):
            devices.pop(key)
    devices.update(
        {
            "dn_i_no_spike_record": recorder("dn_inhibitory_nucleo_olivary"),
            "dn_i_no_voltage_record": recorder("dn_inhibitory_nucleo_olivary", multimeter=True),
            "dn_i_no_ca_record": recorder("dn_inhibitory_nucleo_olivary", multimeter=True, ca_only=True),
            "dn_i_local_spike_record": recorder("dn_inhibitory_local"),
            "dn_i_local_voltage_record": recorder("dn_inhibitory_local", multimeter=True),
            "dn_i_local_ca_record": recorder("dn_inhibitory_local", multimeter=True, ca_only=True),
        }
    )
    payload["storage"]["root"] = "dentate_nucleus_normal_v2.hdf5"
    # One chunk prevents per-chunk integer rounding from changing the requested
    # reduced-population counts while retaining the same physical dimensions.
    payload["network"]["chunk_size"] = [250.0, 180.0, 420.0]
    return payload


def main() -> int:
    OUTPUT.write_text(yaml.safe_dump(build(), sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(OUTPUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
