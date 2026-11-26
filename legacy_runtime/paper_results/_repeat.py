from __future__ import annotations

import shutil
from pathlib import Path


def repeat_h5_path(output_dir, canonical_filename, run_index):
    canonical = Path(canonical_filename)
    return str(Path(output_dir) / "repeats" / f"{canonical.stem}__run{int(run_index):03d}{canonical.suffix}")


def expected_repeat_h5_paths(output_dir, canonical_filename, n_runs):
    return [repeat_h5_path(output_dir, canonical_filename, index) for index in range(1, int(n_runs) + 1)]


def validate_repeat_h5_set(paths, **_kwargs):
    resolved = [str(Path(path)) for path in paths]
    missing = [path for path in resolved if not Path(path).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing repeat H5 files: {missing}")
    return resolved

