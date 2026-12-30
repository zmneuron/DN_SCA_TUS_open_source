from pathlib import Path

from scripts.research.audit_model_hierarchy_timestep import MODEL_HIERARCHY_SOURCE
from scripts.research.network_artifacts import source_hashes


def test_timestep_audit_binds_the_model_hierarchy_source():
    hashes = source_hashes(MODEL_HIERARCHY_SOURCE)
    key = MODEL_HIERARCHY_SOURCE.as_posix()
    assert key in hashes
    assert Path(key).is_file()
