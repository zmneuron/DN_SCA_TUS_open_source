# DN-TUS EMG / motor readout

This directory contains the evidence boundary and acquisition assets for the
non-feedback `DN_E -> EMG` generalized-linear readout.

## Current evidence status

- The default model is `hypothesis_only` and is not eligible for formal DN-TUS
  candidate promotion.
- It maps DN_E rate, burst fraction, ultrasound locking, and rebound peak rate
  to EMG event probability, normalized amplitude, and latency.
- It never feeds predictions back into NEST or changes the normal V2 network.
- Formal fitting requires an openly licensed CSV following
  `open_emg_dataset_template.csv`, a stable source identifier for every row,
  and a recorded SHA-256 digest.
- Predictions outside the fitted four-dimensional convex hull or outside the
  declared output ranges are rejected rather than extrapolated or clipped.

## Evidence levels

- `direct_open_data`: openly available DN_E-resolved neural and EMG pairs.
- `regional_open_data`: openly available regional DN/DCN and EMG pairs; useful
  for downstream validation but not DN-subtype mechanism claims.
- `hypothesis_only`: mechanism-informed engineering defaults without qualifying
  open DN_E/EMG observations.

The repository currently ships only the last category. Empty acquisition
templates are intentionally not treated as observations.
