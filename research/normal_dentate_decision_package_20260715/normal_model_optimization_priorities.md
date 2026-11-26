# Normal dentate model optimization priorities

## Scope

This document covers only the normal rodent dentate-nucleus core. SCA parameters,
TUS parameters, treatment claims and disease comparisons are deliberately excluded.

## Diagnostic reproduction result

The unified Python protocol used the same current-injection sweep and inhibition-release
protocol for the DBBS `dcn_p/dcn_i` EGLIF parameter sets and the current project's
normal DN_E/DN_I calcium-extended EGLIF parameter sets.

- DBBS `dcn_p`: 33.2 Hz at its configured current; DBBS `dcn_i`: 14.0 Hz.
- Current project DN_E: 14.0 Hz at the frozen normal current; current project DN_I: 100.0 Hz.
- These are not yet a biological pass/fail comparison because the published protocols,
  model variants and network context are not identical.
- They are a strong identifiability warning: the current frozen currents are network
  calibration anchors, not demonstrated single-cell physiological fits.

## P0 — must be addressed first

### 1. Normal-state benchmark analysis

- **Problem:** current public analysis is mainly structural H5 inspection and population mean rate.
- **Implement:** add I–F, rheobase, ISI distribution, CV/ISI, burst fraction, pause suppression,
  rebound latency/peak and cross-seed distribution metrics.
- **Acceptance:** every metric has a named protocol, units, silent-neuron handling rule,
  seed policy and literature/reference range; no single mean-rate gate is sufficient.
- **Dependency:** none; this is the first implementation step.

### 2. DN_E/DN_I single-cell calibration

- **Problem:** current normal frozen currents are tuned for network output bands, while
  external EGLIF references produce materially different single-cell baselines.
- **Implement:** calibrate DN_E and DN_I separately using current-injection and inhibition-release
  protocols; record parameter identifiability and preserve the current model as a baseline branch.
- **Acceptance:** each family passes a multi-metric protocol set across a documented distribution,
  not only one firing-rate target.
- **Dependency:** benchmark analysis.

### 3. PC pause and synchrony transmission

- **Problem:** PC inputs are not currently tested as timed, correlated inhibition.
- **Implement:** add paired PC-to-DN protocols with isolated pauses, synchronous pauses,
  jittered pauses and matched-rate asynchronous controls.
- **Acceptance:** report DN spike-time locking, pause transfer, rebound and rate effects separately.
- **Dependency:** benchmark analysis and calibrated DN cells.

### 4. PC–DN short-term synaptic dynamics

- **Problem:** configured Tsodyks-like parameters are not validated against short and long trains.
- **Implement:** add paired-pulse, 10–50 pulse train and seconds-long depression protocols;
  compare static, short-term and slow-depression alternatives.
- **Acceptance:** retain only parameterizations that reproduce the selected normal synaptic
  protocol family without compensating network retuning.
- **Dependency:** PC pause/synchrony protocol.

## P1 — next normal-core improvements

### 5. Cell-type and transmitter-specific connectivity audit

- Audit DN_E, local DN_I, nucleo-olivary and glycinergic/GABAergic roles separately.
- Compare degree distributions, convergence, spatial correlation and microzone assignment with
  DBBS configurations and primary literature.
- Add IO collateral excitation and DN-to-IO loop diagnostics only after cell-level benchmarks pass.

### 6. Evidence-bounded heterogeneity

- Replace identical per-family parameters with documented distributions only after single-cell
  calibration is stable.
- Use global sensitivity and identifiability analysis to avoid trading one parameter against another.
- Require cross-seed and cross-cell distributions in all normal-state reports.

### 7. Structured mossy-fiber and IO inputs

- Keep the parrot-neuron shortcut in the baseline branch.
- Add a normal structured-input branch with explicit rate, burst, synchrony and correlation controls.
- Do not import a full granule/Golgi network until the structured-input benchmark shows a clear need.

## P2/P3 — defer

- Use Steuber/GENESIS and Julia DCN models as single-cell reference targets, not immediate network replacements.
- Evaluate a small multi-compartment DN reference model only after point-neuron benchmark failure is localized.
- Defer complete granule/Golgi/MLI reconstruction and full cortex-to-DN expansion to a separate phase.

## Decision rule

The next implementation phase should modify only the normal branch and analysis layer.
Disease and stimulation branches remain untouched until the normal branch passes the P0
benchmark suite and its parameters can be traced to independent evidence.
