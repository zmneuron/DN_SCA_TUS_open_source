import hashlib
from pathlib import Path

from scripts.research.validate_lcn_auditory_requested_manifest import validate_manifest


def base_payload(path: Path, digest: str):
    return {
        "formal_direct_dn_evidence": False,
        "files": [{"path": path.name, "sha256": digest, "animal_id": "rat01", "condition": "LCN", "split": "discovery"}],
        "required_assertions": {
            "animal_ids_are_stable": True,
            "session_order_is_available": True,
            "stimulation_triggers_are_available": True,
            "excluded_trials_are_identified": True,
            "no_DN_cell_identity_is_claimed": True,
            "no_absolute_DN_parameter_transfer": True,
        },
    }


def test_requested_manifest_accepts_hashed_network_file(tmp_path: Path):
    data = tmp_path / "rat01_lcn.csv"
    data.write_text("trigger,eeg\n0,1\n", encoding="utf-8")
    digest = hashlib.sha256(data.read_bytes()).hexdigest()
    assert validate_manifest(base_payload(data, digest), tmp_path) == []


def test_requested_manifest_rejects_dn_claim_and_split_leakage(tmp_path: Path):
    data = tmp_path / "data.csv"
    data.write_text("x\n", encoding="utf-8")
    digest = hashlib.sha256(data.read_bytes()).hexdigest()
    payload = base_payload(data, digest)
    payload["formal_direct_dn_evidence"] = True
    payload["files"].append({**payload["files"][0], "condition": "AUD", "split": "validation"})
    errors = validate_manifest(payload, tmp_path)
    assert "formal_direct_dn_evidence must be false" in errors
    assert "animal split leakage: rat01" in errors
