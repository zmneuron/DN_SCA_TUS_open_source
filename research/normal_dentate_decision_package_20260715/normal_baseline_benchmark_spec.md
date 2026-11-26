# Normal dentate baseline benchmark specification

## General rules

- Backend: Python with the configured NEST 3.9/BSB environment.
- Scope: normal PC–DN_E–DN_I–IO–mossy-fiber core only.
- Conditions: no SCA, no TUS, no disease or stimulation overlays.
- Every run records commit, environment, seed, resolution, duration, input protocol and
  resolved parameters.
- Population statistics use silent-neuron zero fill; active-neuron summaries are reported
  separately and never substituted for population means.

## Protocols

### A. Intrinsic current injection

- Sweep current around each cell family's configured `I_e`.
- Record spike count, firing rate, first-spike latency, ISI median, ISI CV and burst fraction.
- Estimate rheobase from the first reproducible nonzero response.
- Run the protocol for multiple cells and seeds once heterogeneity is introduced.

### B. Inhibition-release and rebound

- Establish a baseline spontaneous or tonic-input period.
- Apply a controlled inhibitory pulse or train.
- Record pause depth, pause duration, rebound latency, rebound peak rate and recovery rate.
- Compare isolated pulses, synchronous pulses and jittered pulses.

### C. PC pause transmission

- Match mean PC rate across asynchronous and synchronous input conditions.
- Introduce isolated PC pauses with controlled duration and onset jitter.
- Record DN time-locked spikes, pause transfer and rate change.
- Report timing and rate endpoints separately.

### D. PC–DN short-term plasticity

- Run paired pulses over multiple inter-pulse intervals.
- Run short trains at increasing frequencies.
- Run a seconds-long train for slow depression/recovery.
- Fit or compare static, fast Tsodyks-like and slow-depression parameterizations.

### E. Network normal baseline

- Run at least five seeds after protocol-level calibration.
- Record cell-type population rate, silent fraction, ISI/CV distributions,
  burst fraction, PC synchrony, DN pause transfer, rebound and IO loop measures.
- Store raw spike times and derived tables; do not retain only aggregate means.

## Required outputs

- `normal_intrinsic_metrics.csv`
- `normal_rebound_metrics.csv`
- `normal_pc_pause_transfer.csv`
- `normal_synaptic_dynamics.csv`
- `normal_network_distribution.csv`
- protocol plots in PNG/SVG/PDF using Python
- a JSON manifest linking every metric to source data and parameter provenance

## Passing philosophy

There is no single universal numerical threshold at this stage. A benchmark passes only
when the model reproduces the selected literature protocol family within its documented
species, preparation and model-abstraction boundaries, while remaining stable across
independent seeds and without compensatory disease/stimulation overlays.
