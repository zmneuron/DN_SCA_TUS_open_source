# v0.2 calibration change log

Codex 的里程碑式进展记录见 [`codex_progress.md`](codex_progress.md)。

## Baseline

- Reference baseline `v0.1-engineering-reference` was reproduced before code changes.
- Baseline receipt is `results/baseline_v0_1/baseline_receipt.json` and the four-condition snapshot is `results/baseline_v0_1_reproduced.json`.
- The baseline input strategy was per-step Bernoulli events plus independent Gaussian noise. This is retained as historical evidence only.
- Baseline reproduced with `audit_exit=0`, `run_exit=0`, and `pytest_exit=0` under Python 3.10. No biological claim is attached to the result.

## v0.2 issue map

| Issue | v0.2 action | Status |
|---|---|---|
| I01 | Load sparse HDF5 edges with source and target GIDs. | in progress |
| I02 | Make enabled projection configuration authoritative. | in progress |
| I03 | Separate background DC, physical event trains, and OU noise. | in progress |
| I04 | Keep type-specific parameters explicit and mark calibration blocked. | in progress |
| I05 | Add projection-specific exponential kernels and Tsodyks short-term plasticity. | in progress |
| I06 | Reuse one physical event table across dt values. | in progress |
| I07 | Separate MS-cat and MS-K parameters and gate states. | in progress |
| I08 | Add homogeneous pressure proxy and per-GID field interface. | in progress |
| I09 | Expand runtime parameter evidence mapping. | in progress |
| I10 | Replace hard-coded acceptance checks with executable checks. | in progress |
| I11 | Add per-cell spike and trace output with analysis windows. | in progress |

Every completed row will include the changed files, tests, result receipt, and remaining limitations before the v0.2 branch is considered complete.
