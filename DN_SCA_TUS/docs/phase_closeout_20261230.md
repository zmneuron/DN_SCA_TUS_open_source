# DN_SCA_TUS phase closeout

## Scope actually executed

The attached v1.0 plan was copied into `docs/` and treated as the governing design specification. A clean `DN_SCA_TUS/` project tree was created under the source workspace without editing legacy source files. The reference backend implements the six inherited engineering populations, matched input replay, one-parameter PC→DN SCA hypothesis, acoustic pressure-squared proxy, dynamic MS-cat/MS-K gates, signed currents, four conditions, channel ablations, and acceptance receipts.

## Evidence status

All initial cell and synapse values are explicitly D-grade engineering assumptions. DN-TUS conductance, dose, and target-cell kinetics are missing from direct recordings. The data manifest fixes `real_samples=0`, `animal_count=0`, and `biological_validation=false`. The four-condition output is therefore a hypothesis-only engineering replay.

## Gate decision

P0, P2, P3, and P4 engineering checks pass. P1 is blocked by missing target-cell passive/F-I/rebound and synaptic calibration. P5 is blocked by missing DN-TUS voltage-clamp, multi-dose, local pressure calibration, and mechanism-isolation data. P6 is blocked by the absence of independent held-out target recordings and animal-level data. No optimisation was performed against a firing-rate or healthy-sham target.

## Next authorized work

Only data-ingestion and calibration work may advance the blocked gates. A future change must identify the failed measurement, cite its evidence source, record the parameter and version impact, rerun the tests, and preserve this boundary. Expanding the network or adding arbitrary gains is not an allowed substitute for missing evidence.
