# Final single-cell framework

This directory implements the computational core described in
`audits/2026-12-15/LAT-rebuild/FINAL_MODEL_SPEC.md`.

The model is a conductance-based adaptive exponential integrate-and-fire cell
with explicit excitatory and inhibitory event kernels. `four_cell_exchange`
evaluates the fixed DD, UD, DU and UU input/intrinsic combinations using the
same numerical configuration. `compute_metrics` preserves undefined values for
silent or under-sampled cells instead of imputing them.

The implementation is suitable for public healthy-cell data, synthetic
parameter-recovery tests and later mouse-level data. It does not contain an
SCA parameter estimate or an ultrasound dose-response. Those assets remain
blocked until direct observations and acoustic calibration are available.

`data.py` provides the mouse-level record contract. Silent cells and failed
attempts remain in the attempt count, while a mouse without an estimable
primary endpoint receives a missing status and a `None` summary. Partition
validation rejects a mouse appearing in more than one of train, calibration
and held-out sets.

`acoustic.py` provides a fail-closed field format contract. Coordinates must
be in mm and pressure in Pa, with a valid registration matrix, calibration
digest and mouse-specific geometry. Public or synthetic fields can be
inspected, but the decision is only a declaration gate. It does not verify an
external hydrophone file, temperature record or solver receipt.

`validation.py` provides a one-command synthetic four-group dataset, parameter
recovery error reporting and mouse-level held-out evaluation. Every result is
labelled `synthetic`; this validates software behavior and partitioning rather
than disease biology or treatment efficacy.

Example

```python
from dn_sca_tus.final_model import AdExParameters, SimulationConfig, simulate_adex, compute_metrics

result = simulate_adex(
    AdExParameters(),
    config=SimulationConfig(duration_ms=1000, dt_ms=0.05, holding_current_pa=250),
)
print(compute_metrics(result))
```

The unit tests in `tests/unit/test_final_model.py` cover determinism, event
input, silent-cell handling, mechanism contrast algebra and fail-closed input
validation.
