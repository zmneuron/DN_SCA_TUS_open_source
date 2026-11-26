# Open tFUS artifact and label audit

Date: 2026-07-28

## Automated spike-rate QC

- Extreme-rate threshold: 300 Hz in baseline/during/early-post windows.
- Flagged units: 6.
- Failed sessions: 2.
- Affected identifiers: `BH597_3000_200_67_15_S1`, `BH615_3000_200_67_15_S1`.
- Flagged sessions remain in raw outputs but are excluded from response-surface fitting.

## Label resolution

- DANDI 000173 remains unresolved: all 118 local NWB identifiers contain `sham`, despite the repository description mentioning true and sham conditions.
- DANDI 000955 contains no per-unit optotag or CaMKII/PV label in its downloaded NWB unit tables.
- DANDI 001200 uses `celltype_label` for S1/POm recording-region labels; viral identity is session-level metadata.
- DANDI 000945 contains declared waveform-based labels with observed values 1.0=RSU and 2.0=FSU; these remain putative cortical classes and are not mapped to DN subtypes.
- DANDI 001199 contains predominantly 0.0/S1/POm values; 0.0 is unknown and S1/POm are region labels.
- DANDI 000946 audit sample: 12 files; observed labels {'0.0': 24}.
- Although the DANDI 000946 column description declares label 1=RSU and 2=FSU, sampled value `0.0` is treated as unknown and is never coerced to either class.

## Metadata discrepancies

- DANDI 000955 description lists a 400-us pulse-duration condition, while downloaded identifiers contain 600 us instead.
- The S1-POm publication points to DANDI 000946, whereas the smaller DANDI 001199 asset is treated as a separate spike-focused derivative until provenance equivalence is demonstrated.

## Evidence boundary

- No label resolution in this audit creates DN_E, DN_I_local, or DN_I_NO evidence.
- All generated response surfaces remain hypothesis-only with `formal_parameter_transfer=false`.
