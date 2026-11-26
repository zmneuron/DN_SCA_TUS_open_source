from __future__ import annotations

import importlib
import importlib.metadata
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from .assets import verify_assets
from .paths import package_root


@dataclass(frozen=True)
class DoctorCheck:
    name: str
    passed: bool
    detail: str


def run_doctor() -> list[DoctorCheck]:
    checks: list[DoctorCheck] = []
    required_python = {"numpy": "1.26.4", "h5py": "3.16.0", "scipy": "1.13.1"}
    for module, expected in required_python.items():
        try:
            imported = importlib.import_module(module)
            observed = str(getattr(imported, "__version__", "installed"))
            checks.append(DoctorCheck(f"python:{module}", observed == expected, f"{observed}; required={expected}"))
        except Exception as exc:
            checks.append(DoctorCheck(f"python:{module}", False, str(exc)))
    try:
        imported = importlib.import_module("yaml")
        observed = str(getattr(imported, "__version__", "installed"))
        checks.append(DoctorCheck("python:yaml", observed == "6.0.3", f"{observed}; required=6.0.3"))
    except Exception as exc:
        checks.append(DoctorCheck("python:yaml", False, str(exc)))
    for distribution, expected in (("bsb", "7.3.1"), ("bsb-nest", "7.3.1"), ("NESTML", "8.2.0")):
        try:
            observed = importlib.metadata.version(distribution)
            checks.append(DoctorCheck(f"simulation:{distribution}", observed == expected, f"{observed}; required={expected}"))
        except Exception as exc:
            checks.append(DoctorCheck(f"simulation:{distribution}", False, str(exc)))
    try:
        nest = importlib.import_module("nest")
        observed = str(getattr(nest, "__version__", "installed"))
        checks.append(DoctorCheck("simulation:nest", observed == "3.9.0", f"{observed}; required=3.9.0"))
        module_path = Path(
            os.environ.get(
                "DNSCA_CEREBMODULE_PATH",
                str(package_root() / "assets" / "nest_module" / "cerebmodule.so"),
            )
        ).expanduser().resolve()
        build_info_path = module_path.with_name("BUILD_INFO.json")
        build_info = json.loads(build_info_path.read_text(encoding="utf-8"))
        checks.append(
            DoctorCheck(
                "nest_module:configured",
                module_path.is_file() and build_info.get("sha256") == __import__("hashlib").sha256(module_path.read_bytes()).hexdigest(),
                str(module_path),
            )
        )
    except Exception as exc:
        checks.append(DoctorCheck("simulation:nest", False, str(exc)))
    system_site_paths = [path for path in sys.path if path.startswith("/usr/lib/python") and path.endswith("site-packages")]
    checks.append(
        DoctorCheck(
            "python_path_isolation",
            not system_site_paths or not hasattr(sys, "base_prefix") or sys.prefix == sys.base_prefix,
            ";".join(system_site_paths) or "no external system site-packages",
        )
    )
    asset_checks = verify_assets()
    checks.append(
        DoctorCheck(
            "assets",
            bool(asset_checks) and all(row.exists and row.hash_matches for row in asset_checks),
            f"{sum(row.exists and row.hash_matches for row in asset_checks)}/{len(asset_checks)} valid",
        )
    )
    checks.append(
        DoctorCheck(
            "hdf5_file_locking",
            os.environ.get("HDF5_USE_FILE_LOCKING", "").upper() == "FALSE",
            os.environ.get("HDF5_USE_FILE_LOCKING", "unset"),
        )
    )
    try:
        with tempfile.TemporaryDirectory(prefix="dnsca-doctor-") as tmp:
            probe = Path(tmp) / "write-probe"
            probe.write_text("ok", encoding="utf-8")
        checks.append(DoctorCheck("write_path", True, str(package_root())))
    except Exception as exc:
        checks.append(DoctorCheck("write_path", False, str(exc)))
    return checks


def doctor_payload() -> list[dict]:
    return [asdict(row) for row in run_doctor()]
