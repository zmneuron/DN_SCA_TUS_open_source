import json
from pathlib import Path

import pytest

from dn_sca_tus.assets import sha256_file
from dn_sca_tus.simulation import identity as module


def test_identity_tracks_input_and_runtime_content_but_not_output_names(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "software_versions", lambda: {"nest": "test"})
    a = tmp_path / "input_a.json"
    b = tmp_path / "renamed.json"
    a.write_text("same-input"); b.write_text(a.read_text())
    so = tmp_path / "module.so"; so.write_bytes(b"module")
    first = module.execution_identity({"asset": str(a), "module_name": "old", "output_dir_tus": "one", "seed_base": 7}, [a], so)
    second = module.execution_identity({"asset": str(b), "module_name": "new", "output_dir_tus": "two", "seed_base": 7}, [b], so)
    assert first["experiment_key"] == second["experiment_key"]
    b.write_text("different-input")
    assert module.execution_identity({"asset": str(b), "seed_base": 7}, [b], so)["experiment_key"] != first["experiment_key"]
    code = first["material"]["simulation_code_hashes"]
    assert "src/dn_sca_tus/runtime_compat.py" in code
    assert "src/dn_sca_tus/acoustics/schema.py" in code
    assert "src/dn_sca_tus/mechanisms/schema.py" in code
    assert "src/dn_sca_tus/analysis/core.py" not in code


def _completed_run(root):
    run = root / "completed"
    (run / "data").mkdir(parents=True)
    raw = run / "data/response.h5"; raw.write_bytes(b"original-raw")
    (run / "execution_identity.json").write_text(json.dumps({"experiment_key": "key", "status": "completed"}))
    (run / "provenance.json").write_text(json.dumps({"output_hashes": {"data/response.h5": sha256_file(raw)}}))
    return run, raw


def test_reuse_requires_unchanged_raw_and_ignores_reuse_pointer(tmp_path):
    pointer = tmp_path / "pointer"; pointer.mkdir()
    (pointer / "execution_identity.json").write_text(json.dumps({"experiment_key": "key", "status": "reused"}))
    run, raw = _completed_run(tmp_path)
    assert module.prior_execution([tmp_path], {"experiment_key": "key"}, tmp_path / "new")["run_dir"] == str(run)
    raw.write_bytes(b"corrupt-raw")
    with pytest.raises(RuntimeError, match="without reusable"):
        module.prior_execution([tmp_path], {"experiment_key": "key"}, tmp_path / "new")


def test_failure_cannot_be_bypassed_by_renaming(tmp_path):
    (tmp_path / "execution_identity.json").write_text(json.dumps({"experiment_key": "key", "status": "failed", "elapsed_seconds": 15}))
    with pytest.raises(RuntimeError, match="Inspect its recorded failure"):
        module.prior_execution([tmp_path], {"experiment_key": "key"}, tmp_path / "renamed")
