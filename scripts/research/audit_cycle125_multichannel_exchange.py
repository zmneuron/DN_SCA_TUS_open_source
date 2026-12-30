"""Independent engineering audit for multi-channel DD/UD/DU/UU exchange.

The fixture is synthetic and exists only to exercise the native transport,
input-axis identity and readout contract.  It cannot provide a biological
synaptic-source or SCA/TUS mechanism claim.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (
    MultiChannelSynapticPlan,
    NetworkState,
    build_common_synaptic_time_axis,
    build_default_manifest,
    four_network_exchange,
    make_synthetic_waveform,
)


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "research/full_network_rebuild_20261219/cycle_125/multichannel_exchange_01"


def _axis(cell_id: str, epsc_pA: float):
    epsc = make_synthetic_waveform(
        np.full(49, epsc_pA), sample_interval_ms=0.1, receptor="EPSC",
        holding_mV=-60.0, animal_id="synthetic_mouse", cell_id=cell_id,
        recording_id="cycle125_exchange_audit",
    )
    ipsc = make_synthetic_waveform(
        np.zeros(49), sample_interval_ms=0.1, receptor="IPSC",
        holding_mV=0.0, animal_id="synthetic_mouse", cell_id=cell_id,
        recording_id="cycle125_exchange_audit",
    )
    return build_common_synaptic_time_axis(epsc, ipsc, dt_ms=0.1, duration_ms=4.9)


def _plan(epsc_pA: float) -> MultiChannelSynapticPlan:
    return MultiChannelSynapticPlan(
        "Lat_E_L",
        ((0, _axis("synthetic_cell_0", epsc_pA)),
         (1, _axis("synthetic_cell_1", epsc_pA))),
    )


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    result = four_network_exchange(
        build_default_manifest(),
        disease_input=NetworkState("D", {}, {}, multi_synaptic_plan=_plan(0.0)),
        tus_input=NetworkState("U", {}, {}, multi_synaptic_plan=_plan(-100.0)),
        disease_intrinsic={}, tus_intrinsic={}, seed=11, duration_ms=5.0,
        metric="spike_count", readout_population="Lat_E_L", record_inputs=True,
    )
    assert result.input_comparison["biological_validation"] is False
    assert result.synaptic_readouts["UD"]["present"] is True
    assert result.synaptic_readouts["UD"]["source_attribution"] == "none_without_pathway_identity"
    assert result.state_receipts["UD"]["multichannel_synaptic_delivery"][
        "delivery_status"
    ] == "verified_native_engineering_transport"
    assert result.state_receipts["UD"]["port_observation"][
        "source_split"
    ]["native_window_verified"] is True
    assert result.delta_input != 0.0
    assert np.isclose(
        result.delta_total,
        result.delta_input + result.delta_intrinsic + result.interaction,
        rtol=0.0, atol=1e-12,
    )
    receipt = {
        "schema": "cycle-125-multichannel-exchange-audit/1",
        "passed": True,
        "focused_checks": [
            "DD_and_DU_share_disease_plan",
            "UD_and_UU_share_tus_plan",
            "native_delivery_verified",
            "record_inputs_source_split_verified",
            "per_channel_synaptic_readout_exported",
            "four_state_algebra_closes",
        ],
        "readout_schema": "mechanism-multichannel-synaptic-readout/1",
        "readout_source_attribution": result.synaptic_readouts["UD"]["source_attribution"],
        "delta_input_engineering": result.delta_input,
        "engineering_only": True,
        "biological_validation": False,
        "real_samples": 0,
        "animal_count": 0,
        "disease_profile": "SCA_unspecified",
        "mechanism_claim": "none",
        "source_hashes": {
            "mechanism.py": sha(ROOT / "src/dn_sca_tus/full_network/mechanism.py"),
            "exchange_origin.py": sha(ROOT / "src/dn_sca_tus/full_network/exchange_origin.py"),
            "exchange_checks.py": sha(ROOT / "src/dn_sca_tus/full_network/exchange_checks.py"),
            "neural_kernel.c": sha(ROOT / "src/dn_sca_tus/full_network/backend/neural_kernel.c"),
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "mechanism_exchange_audit_receipt.json"
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
