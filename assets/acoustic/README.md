# Acoustic assets

Ratlas-LH real-anatomy research fields are present, but no formal registered DN-selective pressure map exists. The research anatomy lacks an explicit DN mask, Purkinje-cell-layer mask and HU-calibrated acoustic material map; current v54 fixtures also fail three-grid convergence, while older k-Wave fields predate the atlas-based PC-region proxy. `real_field_status.json` therefore remains intentionally blocked.

Generate the engineering proxy with:

```bash
PYTHONPATH=src .venv/bin/python scripts/acoustic/generate_parameterized_phantom.py \
  --config models/acoustic/parameterized_phantom.yaml \
  --output /tmp/dn_acoustic_phantom.h5
```

The resulting file is an analytic Gaussian proxy, not a k-Wave skull-propagation result and not eligible for model registration.
