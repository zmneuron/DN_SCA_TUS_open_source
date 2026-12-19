# Full-network rebuild optimization log (2026-12-19)

## Scope

This log records only the isolated branch `codex/full-network-rebuild-20261219`. The legacy repository and its synchronization configuration were not modified.

## Change completed

The dynamic conductance backend now instantiates the same populations declared by `models/full_network/full_network_v1.json`.

- Added explicit reduced-network populations `Granule_L`, `Golgi_L`, `Basket_L`, and `Stellate_L`.
- Added seven fixed cortical-interface pathways linking the new cerebellar cortical populations to Purkinje cells and the existing mossy-fiber input.
- Kept the registered BSB core graph and all four condition runs on one scaffold.
- Corrected the population parameter arrays to include the leading population count required by the backend schema.
- Kept strict manifest/backend identity checking enabled.
- Added a fixed-scaffold four-state exchange (`DD`, `UD`, `DU`, `UU`) with
  separate pathway and intrinsic overrides. The interface reports input,
  intrinsic, total and interaction terms for the engineering `spike_count`
  readout.

## Engineering acceptance

- Dynamic backend inventory: 2,576 cells, 49 pathways, 70,428 generated edges.
- Manifest inventory: 2,576 cells, 49 pathways in the dynamic backend, and 46,540 registered core edges.
- Targeted test set: 28 passed, including the four-state exchange and override
  validation tests.
- Four conditions `H_sham`, `D_sham`, `H_TUS`, `D_TUS` completed 20 ms smoke runs at `dt=0.1 ms` with strict mode enabled.
- Time-step smoke runs at `dt=0.1`, `0.05`, and `0.025 ms` were recorded in `smoke_receipts.json`.
- A synthetic four-state exchange receipt is recorded in
  `mechanism_exchange_receipt.json`.
- The four-condition runner is reproducible with
  `PYTHONPATH=src python3 scripts/research/run_full_network_rebuild_smoke.py
  --output <receipt.json>`.
- An explicit, synthetic `hypothesis` disease profile smoke receipt is recorded
  in `hypothesis_profile_receipts.json`. The default `SCA_unspecified` path is
  intentionally neutral until subtype- and age-matched measurements exist.
- Relative to the `0.025 ms` run, the delivered alpha-area changed by at most
  0.255% across the tested time steps. Spike counts differed by at most eight
  events over the 20 ms engineering window. This is a numerical smoke result,
  not a biological stability claim.

## Evidence boundary

These are engineering smoke tests. They do not validate mouse cell counts, SCA biology, ultrasound cellular mechanisms, or behavioral efficacy. The disease profile remains `SCA_unspecified`. The ultrasound smoke exposure uses an explicitly synthetic pressure and gain only to test route plumbing. The uploaded ultrasound receipt is a measured field prior and is not converted from mV to Pa.

The neutral default disease path produces the same numerical condition as the
healthy path by design. A separate hypothesis-labelled profile demonstrates
that pathway and intrinsic overrides can produce a disease-state run without
changing the scaffold. It must not be read as an SCA phenotype estimate.

The mechanism exchange uses synthetic pathway and intrinsic overrides to verify
the decomposition algebra. Its `delta_input`, `delta_intrinsic` and
`interaction` values are not estimates of biological contributions.

## Failed or unavailable checks

The repository-wide pytest invocation was not executable in the current Python
3.9 environment. Collection still fails in unrelated legacy modules that use
Python 3.10 union-type syntax, and some repository-wide evidence tests require
optional `pypdf` and `nibabel` packages. PyYAML was installed for this check.
The targeted full-network tests remain the valid acceptance set for this
change. No failed run was deleted.

## Next gate

Before biological claims or dose optimization, add subtype- and age-matched animal electrophysiology, pressure-calibrated acoustic field data, temperature records, direct/sensory/off-focus controls, and animal-level held-out validation. Until then the branch remains an engineering reconstruction with hypothesis-labelled disease and TUS transfer functions.
