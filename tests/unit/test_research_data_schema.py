from __future__ import annotations

import hashlib

import pytest

from dn_sca_tus.research_data import EvidenceTier, ManifestError, parse_open_data_manifest


def _payload() -> dict:
    return {
        "schema_version": "1.0",
        "manifest_id": "test-manifest",
        "records": [
            {
                "dataset_id": "dn-e-direct",
                "dataset_type": "dn-cell-response",
                "evidence_tier": "tier_a",
                "source_type": "local_file",
                "source_uri": "fixtures/data.csv",
                "destination": "dn/data.csv",
                "expected_sha256": hashlib.sha256(b"data").hexdigest(),
                "license": {
                    "identifier": "CC-BY-4.0",
                    "url": "https://creativecommons.org/licenses/by/4.0/",
                    "redistribution_allowed": True,
                },
                "metadata": {
                    "cell_type": "dn_excitatory_glutamatergic",
                    "identity_method": "genetic",
                    "acoustic_parameters": {"pressure_kpa": 300},
                    "response_windows": ["pre", "during", "post"],
                },
            }
        ],
    }


def test_parses_tier_a_with_required_cell_evidence_metadata():
    manifest = parse_open_data_manifest(_payload())
    assert manifest.records[0].evidence_tier is EvidenceTier.A
    assert manifest.records[0].license.approved is True


def test_tier_a_requires_identity_acoustics_and_response_windows():
    payload = _payload()
    payload["records"][0]["metadata"].pop("identity_method")
    with pytest.raises(ManifestError, match="identity_method"):
        parse_open_data_manifest(payload)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("source_uri", "../secret.csv", "safe manifest-relative"),
        ("destination", "../outside.csv", "safe relative"),
        ("expected_sha256", "not-a-hash", "64 lowercase hex"),
    ],
)
def test_rejects_unsafe_paths_and_invalid_hash(field: str, value: str, message: str):
    payload = _payload()
    payload["records"][0][field] = value
    with pytest.raises(ManifestError, match=message):
        parse_open_data_manifest(payload)


def test_rejects_duplicate_ids_and_destinations():
    payload = _payload()
    duplicate = dict(payload["records"][0])
    payload["records"].append(duplicate)
    with pytest.raises(ManifestError, match="duplicate dataset_id"):
        parse_open_data_manifest(payload)
