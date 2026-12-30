from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _manifest():
    return json.loads((ROOT / "src/dn_sca_tus/full_network/manifest_v2.json").read_text())


def _parameters():
    return json.loads((ROOT / "src/dn_sca_tus/full_network/backend/neural_parameters.json").read_text())


def test_pc_dn_route_uses_inhibitory_sign_and_port():
    route = next(row for row in _manifest()["pathways"] if row["name"] == "PC_DN_E")
    assert route["source"] == "PC_L"
    assert route["target"] == "Lat_E_L"
    assert route["sign"] == "inhibitory"
    assert route["port"] == "IN"


def test_pc_dn_legacy_alias_is_not_used_as_transmitter_identity():
    route = next(row for row in _manifest()["pathways"] if row["name"] == "PC_DN_E")
    assert route["backend_name"] == "purkinje_to_dn_excitatory_glutamatergic"
    params = _parameters()["scaffold_paths"][route["backend_name"]]
    assert params[3] == "IN"
    assert params[5] > 0
