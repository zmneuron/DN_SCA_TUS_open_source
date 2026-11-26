import hashlib
import json
import stat

import numpy as np

from scripts.research.audit_pc_dcn_timing_probe import DEFAULT_OUTPUT, ROOT, build_audit
from scripts.research.run_pc_dcn_timing_probe import CONTRACT_PATH, matched_pc_spike_trains


def test_matched_pc_trains_are_grid_aligned_unique_and_count_matched():
    kwargs = {
        "pc_count": 3,
        "rate_hz": 50.0,
        "duration_ms": 1000.0,
        "burn_in_ms": 100.0,
        "synchrony_fraction": 0.25,
        "anchor_interval_ms": 20.0,
    }
    asynchronous, _ = matched_pc_spike_trains(
        np.random.default_rng(7), condition="matched_asynchronous", **kwargs
    )
    synchronous, _ = matched_pc_spike_trains(
        np.random.default_rng(7), condition="matched_synchronous", **kwargs
    )
    for async_train, sync_train in zip(asynchronous, synchronous):
        assert len(async_train) == len(sync_train) == 50
        assert len(async_train) == len(set(async_train))
        assert len(sync_train) == len(set(sync_train))
        assert all(abs(time * 10 - round(time * 10)) < 1e-9 for time in async_train + sync_train)


def test_completed_frozen_probe_failure_is_preserved_not_rescued_by_mean_rate():
    audit = build_audit()
    assert audit["status"] == "failed_primary_event_locked_gate_gross_rate_suppression_only"
    assert audit["primary_gate_passed"] is False
    assert audit["primary_gate"]["negative_seed_count"] == 0
    assert audit["post_hoc_failure_characterization"]["gross_active_rate_negative_seed_count"] == 10
    assert audit["model_decision"]["dynamic_pc_to_dn_e_0_5ms_compatibility_demonstrated"] is False
    assert audit["model_decision"]["parameter_retuning_allowed"] is False


def test_timing_contract_and_audit_are_hashed_and_read_only():
    audit = json.loads(DEFAULT_OUTPUT.read_text())
    assert stat.S_IMODE(CONTRACT_PATH.stat().st_mode) == 0o444
    assert stat.S_IMODE(DEFAULT_OUTPUT.stat().st_mode) == 0o444
    for relative_path, expected_hash in audit["source_hashes"].items():
        path = ROOT / relative_path
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_hash
