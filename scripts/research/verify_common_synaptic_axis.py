"""Independent arithmetic recheck for a common EPSC/IPSC axis receipt."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np


def digest(values: np.ndarray) -> str:
    return sha256(np.asarray(values, dtype="<f8").tobytes()).hexdigest()


def verify(folder: Path) -> dict[str, object]:
    payload = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    with np.load(folder / "common_axis_arrays.npz", allow_pickle=False) as data:
        epsc = np.asarray(data["epsc_outward_pA"], dtype="<f8")
        ipsc = np.asarray(data["ipsc_outward_pA"], dtype="<f8")
        total = np.asarray(data["superposed_outward_pA"], dtype="<f8")
    axis = payload["common_axis"]
    checks = {
        "steps": len(epsc) == len(ipsc) == len(total) == axis["steps"],
        "finite": bool(np.isfinite(epsc).all() and np.isfinite(ipsc).all() and np.isfinite(total).all()),
        "epsc_digest": digest(epsc) == axis["epsc_array_sha256"],
        "ipsc_digest": digest(ipsc) == axis["ipsc_array_sha256"],
        "source_digests_present": all(len(axis[name]) == 64 for name in
                                       ("epsc_outward_sha256", "ipsc_outward_sha256")),
        "superposition": bool(np.array_equal(total, epsc + ipsc)),
        "charge": abs(float(np.sum(epsc) * axis["dt_ms"]) - axis["epsc_charge_pA_ms"]) <= 1e-12
                  and abs(float(np.sum(ipsc) * axis["dt_ms"]) - axis["ipsc_charge_pA_ms"]) <= 1e-12,
        "boundary": payload["biological_validation"] is False and payload["real_samples"] == 0,
    }
    if not all(checks.values()):
        raise SystemExit(json.dumps(checks, ensure_ascii=False))
    result = {
        "schema": "common-synaptic-axis-independent-recheck/1",
        "source": "../receipt.json",
        "checks": checks,
        "claim_boundary": "Arithmetic recheck only; no biological or animal evidence.",
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    (folder / "independent_recheck.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    verify(parser.parse_args().folder)

