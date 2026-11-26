from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

from ...paths import legacy_root, package_root


EXTENSIONS = tuple(f"dn{number}" for number in range(25, 60))


def list_extensions() -> tuple[str, ...]:
    return EXTENSIONS


def _extension_dir(extension_id: str) -> Path:
    if extension_id not in EXTENSIONS:
        raise ValueError(f"Unsupported extension {extension_id!r}")
    matches = sorted((legacy_root() / "paper_results").glob(f"{int(extension_id[2:])}_*"))
    if not matches:
        raise FileNotFoundError(f"No bundled directory for {extension_id}")
    if extension_id == "dn30" and len(matches) > 1:
        matches = [path for path in matches if path.name == "30_dn_direct_tus_spiking_microzone"]
    return matches[0]


def _configure_stage_module(module, output_dir: Path) -> None:
    module.MODULE_DIR = output_dir
    module.DATA_ROOT = output_dir / "data"
    module.FIGURES_DIR = output_dir / "figures"
    nested_gate = getattr(module, "gate25", None)
    if nested_gate is not None:
        nested_gate.MODULE_DIR = output_dir / "dn25_support"
        nested_gate.DATA_ROOT = output_dir / "dn25_support" / "data"
        nested_gate.FIGURES_DIR = output_dir / "dn25_support" / "figures"


def run_extension(
    extension_id: str,
    *,
    output_dir: Path,
    input_path: Path | None = None,
    seed: int | None = None,
    n_runs: int = 1,
) -> dict:
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if extension_id in {"dn25", "dn26"}:
        stage_by_runs = {1: "smoke", 6: "n6", 10: "n10_candidate"}
        if n_runs not in stage_by_runs:
            raise ValueError(f"{extension_id} supports n_runs 1, 6, or 10; observed {n_runs}")
        result_path = output_dir / "worker_result.json"
        log_dir = output_dir / "logs"
        log_dir.mkdir(exist_ok=True)
        environment = os.environ.copy()
        environment.update(
            {
                "DNSCA_PACKAGE_ROOT": str(package_root()),
                "DNSCA_CEREBMODULE_PATH": str(
                    Path(
                        os.environ.get(
                            "DNSCA_CEREBMODULE_PATH",
                            str(package_root() / "assets" / "nest_module" / "cerebmodule.so"),
                        )
                    ).expanduser().resolve()
                ),
                "HDF5_USE_FILE_LOCKING": "FALSE",
            }
        )
        environment["PYTHONPATH"] = os.pathsep.join(
            [str(package_root() / "src"), str(legacy_root()), environment.get("PYTHONPATH", "")]
        )
        command = [
            sys.executable,
            "-m",
            "dn_sca_tus.extensions.dn_direct.stage_worker",
            "--extension",
            extension_id,
            "--stage",
            stage_by_runs[n_runs],
            "--output-dir",
            str(output_dir),
            "--result",
            str(result_path),
            "--n-runs",
            str(n_runs),
        ]
        if seed is not None:
            command.extend(["--seed", str(seed)])
        with (log_dir / "extension.log").open("w", encoding="utf-8") as log:
            completed = subprocess.run(
                command,
                cwd=legacy_root(),
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            )
        payload = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else {}
        if completed.returncode != 0 or not payload.get("ok"):
            raise RuntimeError(str(payload.get("error", f"{extension_id} worker exited {completed.returncode}")))
        return payload["results"]
    extension_dir = _extension_dir(extension_id)
    run_path = extension_dir / "run.py"
    spec = importlib.util.spec_from_file_location(f"dnsca_{extension_id}", run_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load extension: {run_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    kwargs = {}
    if seed is not None:
        kwargs["seed"] = seed
    if input_path is not None:
        resolved_input = input_path.resolve()
        if extension_id in {"dn54", "dn55"}:
            kwargs["data_pack_dir"] = resolved_input
        elif extension_id in {"dn57", "dn58"}:
            kwargs["trajectory_input"] = resolved_input
        elif extension_id == "dn59":
            kwargs["raw_input"] = resolved_input
    if extension_id == "dn59" and input_path is None:
        raise ValueError("dn59 requires --input")
    if not hasattr(module, "run_experiment"):
        raise AttributeError(f"Extension {extension_id} has no run_experiment API")
    return module.run_experiment(output_dir, **kwargs)
