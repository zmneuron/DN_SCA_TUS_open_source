# Normal dentate-nucleus V2 candidate

`mainline.normal_v2_candidate` is an isolated healthy-network candidate. It does not replace `mainline.normal` and is not propagated to SCA or TUS configurations.

## Implemented scope

- Exact scaffold populations: DN_E 225, DN_I_NO 112 and DN_I_local 37.
- Separate DN_I_NO and DN_I_local cell models, recorders, parameter families and connection responsibilities.
- DN_I_NO projects only to IO; DN_I_local provides local inhibition.
- Candidate parameter schema validation fails on unknown keys, missing provenance metadata and declared-bound violations.
- Independent Python/NEST intrinsic and rebound protocols.
- Matched-rate PC timing sweeps and Tsodyks single/parallel-component synapse sweeps.
- SciPy differential-evolution plus least-squares calibration interface with 20 retained candidates.
- IO-specific calibration protocol with `I_e`, `V_th` and `lambda_0` search, plus NO→IO open/closed-loop controls.
- Extended H5 population, per-cell, pause, synapse and cross-seed outputs.
- Strict V2 validation reads all repeat H5 files, removes identical duplicate recorders, requires all requested runs to complete, enforces at least 90% per-run guardrail passes, checks DN_E silent fraction and verifies cross-seed median and 90% intervals.

## Commands

```bash
source scripts/activate_arm64_env.sh
dnsca scaffold build --condition normal-v2 --output /tmp/normal_v2.hdf5 --force
dnsca benchmark normal-v2 --protocol intrinsic --output-dir outputs/normal_v2/intrinsic
dnsca benchmark normal-v2 --protocol rebound --output-dir outputs/normal_v2/rebound
dnsca benchmark normal-v2 --protocol pc-timing --output-dir outputs/normal_v2/pc_timing
dnsca benchmark normal-v2 --protocol synapse --output-dir outputs/normal_v2/synapse
dnsca benchmark normal-v2 --protocol no-io-loop --output-dir outputs/normal_v2/no_io_loop
dnsca calibrate normal-v2 --stage intrinsic --output-dir outputs/normal_v2/calibration
dnsca run --model mainline.normal_v2_candidate --n-runs 10 --output-dir runs
dnsca analyze --run-dir <run-directory>
dnsca validate --run-dir <run-directory> --strict
```

## Current scientific status

The IO-specific calibration selected approximately `I_e=590.4 pA`, `V_th=-39.9 mV` and `lambda_0=0.21`. Across ten seeds, the isolated IO rate was `1.0–2.78 Hz`. The NO→IO control gave `1.78 Hz` open-loop and `0.78 Hz` closed-loop with six NO cells and weight `-0.045`, so both the frequency and inhibitory-direction gates passed.

The final calibrated network uses DN_I_NO tonic input `-9.0 pA` and MF→DN_I_NO weight `0.5`. A real `n=10` run completed successfully. All five core populations passed their guardrails in `10/10` runs: DN_E median `66.19 Hz`, DN_I_NO `29.73 Hz`, DN_I_local `13.55 Hz`, PC `58.62 Hz` and IO `1.34 Hz`. Every cross-seed 5th–95th percentile interval remained inside its hard guardrail, and the maximum DN_E silent fraction was `0.0`.

The NO→IO benchmark now runs ten independent seeds. At the selected weight `-0.045`, open-loop IO median rate was `1.50 Hz` and closed-loop median rate was `0.61 Hz`; inhibition reduced IO firing in `10/10` seeds and both open- and closed-loop rates remained in the `0.1–3 Hz` target in `10/10` seeds.

The implemented IO, NO→IO and network-rate gates therefore pass strict validation. The model remains `mainline.normal_v2_candidate`, and `mainline.normal` remains unchanged, because the explicit zone-aware PC convergence strategy, full-network causal PC synchrony/pause experiments and experimental decision on the slow parallel PC→DN synapse remain outside the completed gate set.

The PC microzone labels are preserved in the scaffold. The requested two-thirds single-zone/one-third mixed-zone convergence rule still requires a dedicated BSB connection strategy and is not claimed as completed by the current candidate.

The PC timing benchmark generates matched-rate input statistics and directional metrics, but it is not a substitute for a full-network causal synchrony experiment. The parallel synapse protocol is a candidate comparison and does not promote the slow component without experimental-fit improvement.
