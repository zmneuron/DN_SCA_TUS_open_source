# Ratlas-LH 3D research acoustic workflow

This directory contains downsampled three-dimensional research fixtures and optional k-Wave Python/CPU outputs.

The official file license is now resolved as CC BY-NC-SA 4.0. The v54 fixtures use Ratlas-LH atlas labels 4 and 5 (cerebellar molecular and granule layers) as a conservative PC off-target region proxy instead of the former posterior-surface shell. This is not a Purkinje-cell-layer mask. DN remains a stereotactic ellipsoid proxy, and the micro-CT signal has no HU calibration or acoustic material mapping. Every asset remains `research_only` or `hypothesis_only`, sets `formal_use_allowed=false`, and cannot satisfy the candidate acoustic gate.

The three-grid fixture study still fails DN-pressure, focus-centroid and focal-volume convergence. Existing k-Wave HDF5 files predate the v54 PC proxy and are marked stale for current PC off-target analysis until explicitly rerun.

Run the deterministic three-grid fixture study:

```bash
.venv/bin/python scripts/acoustic/kwave_3d/run_convergence.py \
  --config models/acoustic/ratlas_lh_research_3d.yaml \
  --output-dir research/kwave_runtime/ratlas_lh_3d
```

Run the reduced k-Wave CPU study explicitly:

```bash
PYTHONPATH="$PWD/research/kwave_runtime/source/k-wave-python" \
  "$HOME/.cache/dn-sca-tus-kwave-runtime/bin/python" \
  scripts/acoustic/kwave_3d/run_ratlas_lh_3d.py \
  --config models/acoustic/ratlas_lh_research_3d.yaml \
  --backend kwave \
  --downsample 12 \
  --output research/kwave_runtime/ratlas_lh_3d/ratlas_lh_3d_kwave_factor12.h5
```
