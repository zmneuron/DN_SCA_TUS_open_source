# Normal V2 implementation status

## Completed engineering gates

- Added `mainline.normal_v2_candidate` while preserving `mainline.normal`.
- Compiled and bundled an exact 225/112/37 V2 scaffold.
- Completed V2 dry-run, real `n=1` and real `n=10` execution.
- Added intrinsic, rebound, PC timing, synapse, network and calibration CLI interfaces.
- Added repeat-aware recorder-level H5 analysis, exact duplicate-recorder removal and strict 9/10 physiological guardrails.
- Added IO-specific intrinsic calibration and ten-seed NO→IO open/closed-loop validation.
- Preserved all legacy mainline tests and SCA/TUS parameter files.

## Final calibrated network result

| Population | n=10 median (Hz) | 5th–95th percentile (Hz) | Guardrail | Passing runs |
|---|---:|---:|---:|---:|
| DN_E | 66.19 | 65.36–66.98 | 30–80 | 10/10 |
| DN_I_local | 13.55 | 13.25–13.78 | 5–25 | 10/10 |
| DN_I_NO | 29.73 | 29.66–29.80 | 5–30 | 10/10 |
| PC | 58.62 | 58.53–58.75 | 40–80 | 10/10 |
| IO | 1.34 | 1.26–1.48 | 0.1–3 | 10/10 |

The isolated IO calibration selected approximately `I_e=590.4 pA`, `V_th=-39.9 mV`, `lambda_0=0.21`; ten-seed isolated IO rates were `1.0–2.78 Hz`. The selected DN_I_NO network settings are tonic input `-9.0 pA` and MF→DN_I_NO weight `0.5`. In the ten-seed NO→IO control, median IO firing changed from `1.50 Hz` open-loop to `0.61 Hz` closed-loop. The inhibitory direction, open-loop range and closed-loop range each passed in `10/10` seeds.

The real network run completed all ten seeds. Strict validation reports both `passed=true` and `scientific_gate_pass=true`; all populations passed in `10/10` runs, all cross-seed 90% intervals stayed inside the configured hard guardrails, and DN_E maximum silent fraction was `0.0`. The full Python test suite reports `44 passed`.

## Promotion blockers

1. Implement and compare the explicit zone-aware PC convergence strategy against the random control.
2. Replace the matched-rate timing surrogate with full-network PC synchrony/pause stimulation.
3. Decide whether the slow parallel PC→DN component improves experimental-fit protocols enough to enter V2.
4. Add explicit closed-loop excitation–inhibition interval scans rather than using a fixed delay alone.

The targeted IO, NO→IO and network-rate optimization is complete. No canonical pointer is changed, and no V2 parameters are propagated to SCA or TUS branches until the remaining mechanism-level promotion blockers are resolved.
