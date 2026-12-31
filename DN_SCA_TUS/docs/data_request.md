# Data request for biological calibration

The v0.2 code can run an explicitly synthetic engineering reference. The following data remain required before biological promotion.

- Cell-resolved DN-E, DN-I-NO, and DN-I-local passive properties, F-I, spontaneous firing, adaptation, rebound, and recording metadata.
- PC→DN voltage-clamp recordings with target identity, holding potential, stimulation protocol, IPSC kinetics, charge, and short-term recovery.
- MF and local-inhibitory pathway recordings with receptor identity, latency, weight, and kinetics.
- Target-cell TUS recordings across multiple holding potentials and doses with MS-cat/MS-K isolation or intervention.
- In-situ local acoustic pressure calibration with field coordinates and skull or tissue transmission metadata.
- Independent held-out cells or animals for calibration and prediction.

Until these inputs are available, `real_samples` and `animal_count` remain zero and `biological_validation` remains false. Literature-derived aggregates are stored as conditional priors and are not counted as animals.
