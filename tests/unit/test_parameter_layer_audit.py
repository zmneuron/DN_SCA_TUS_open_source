from pathlib import Path

from scripts.research.audit_parameter_layers import audit


ROOT = Path(__file__).resolve().parents[2]


def test_parameter_layers_have_separate_runtime_contracts():
    result = audit(ROOT)
    assert result["summary"]["failed"] == 0
    assert result["checks"]["manifest_backend_hash_pin"] is True
    assert result["checks"]["legacy_and_backend_are_distinct_assets"] is True
    assert result["checks"]["full_network_does_not_import_legacy_parameter_file"] is True
    assert result["checks"]["benchmark_does_not_import_full_network_parameter_file"] is True
    assert result["global_boundary"] == {
        "SCA_unspecified": True,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
        "scientific_completion": False,
    }
