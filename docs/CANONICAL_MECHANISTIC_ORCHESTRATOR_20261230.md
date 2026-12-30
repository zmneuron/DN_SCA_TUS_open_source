# Canonical mechanism protocol orchestrator

This document describes the cycle-146 production path from a mechanistic TUS
protocol to the canonical conductance backend.

## Entry point

`FullNetworkRunner.run_raw` accepts the following explicit arguments:

```python
runner.run(
    "D_TUS",
    duration_ms=4250.0,
    exposure=exposure,
    tus_route_override="direct_lcn",
    mechanism_protocol_source="assets/protocols/dn_tus/mechanistic/enhancement_direct_gain.json",
    mechanism_mode="direct_only",
    mechanism_evidence_mode="hypothesis-only",
    mechanism_opt_in=True,
)
```

The call is rejected unless `mechanism_opt_in=True`. The default runner path
does not construct a mechanism plan and remains unchanged.

## Checks performed

The orchestrator performs these checks before a network state is advanced.

- Protocol pressure in kPa is converted to the declared `pressure_pa` unit for
  an equality check. This is a unit conversion only. It does not calibrate the
  in-situ acoustic pressure.
- Carrier frequency, PRF, duty cycle and route must match the explicit
  `AcousticExposure`.
- The runtime plan clock must match the runner clock.
- A single closed-grid terminal sample may be removed to obtain the runner's
  left-edge interval `[0, duration_ms)`. Other length or time mismatches are
  rejected.
- A nonzero sensory-rate trace is rejected because the canonical runner has no
  sensory-rate transport. It is never silently discarded.
- The conductance adapter must report `ready_conductance_transport`.

The receipt records the protocol SHA-256, protocol status, evidence level,
producer and runner clocks, pressure calibration status, and biological
validation status.

## Evidence boundary

Current protocol assets are `blocked_hypothesis_only`. The orchestrator is an
engineering transport path. It does not establish an SCA subtype mechanism,
direct LCN action, a TUS dose, a treatment effect or behavior improvement.
The current global state remains `SCA_unspecified`, `real_samples=0`,
`animal_count=0`, `biological_validation=false` and
`formal_candidate_ready=false`.

## Reproduction

```bash
bash scripts/run_canonical_python.sh \
  research/full_network_rebuild_20261219/cycle-146/mechanistic_orchestrator_01/independent_orchestration_probe.py

bash scripts/run_canonical_python.sh -m pytest -q \
  tests/unit/test_mechanistic_orchestrator.py \
  tests/unit/test_mechanistic_backend_runner_integration.py \
  tests/unit/test_dn_tus_preregistration.py
```

The actual canonical-chain engineering probe and its failed clock attempts are
stored under
`research/full_network_rebuild_20261219/cycle-146/mechanistic_orchestrator_01/`.
