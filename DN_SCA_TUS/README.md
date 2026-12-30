# DN_SCA_TUS isolated model

This directory is an independent, evidence-gated reconstruction of the proposed DN_SCA_TUS project. The parent `DN_SCA_TUS_open_source` repository remains the historical source and is not modified by this implementation.

The runnable P0–P4 reference path contains six engineering populations with the inherited 946-unit scaffold, a single PC→DN inhibitory retention parameter `alpha`, and a two-path mechanosensitive TUS module. The reference backend is pure Python and is intended to make equations, signs, units, matched inputs, and stop conditions testable before an optional BSB/NEST adapter is considered.

## Run

```bash
cd DN_SCA_TUS
PYTHONPATH=src python3 -m dn_sca_tus audit --root .
PYTHONPATH=src python3 -m dn_sca_tus run --config configs/experiments.yaml --output results/four_conditions.json
```

The output is explicitly marked `biological_validation: false`, `real_samples: 0`, and `animal_count: 0`. The D-grade TUS conductances are engineering placeholders and are never presented as DN measurements.

## Phase status

- P0 isolation and migration manifest: engineering pass.
- P1 direct single-cell calibration: blocked because target DN recordings are absent.
- P2 healthy six-population reference network: engineering pass.
- P3 alpha-only SCA hypothesis: engineering pass, hypothesis only.
- P4 acoustic/gate/current reference: engineering pass, hypothesis only.
- P5 coupled biological prediction and P6 independent validation: blocked until target-cell and held-out animal data exist.

Run `pytest -q` from this directory for the unit, integration, and regression gates.
