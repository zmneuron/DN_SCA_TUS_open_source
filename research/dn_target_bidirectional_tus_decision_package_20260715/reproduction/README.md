# Reproduction notes

## Completed

1. `deep_dn_acoustic_proxy_summary.csv`: real V2 scaffold placement with current broad field and a DN-centred geometry-screening field.
2. `pc_sonic_lookup_audit.csv`: complete audit of the bundled offline PC SONIC lookup; every row is marked `dn_transfer_allowed=false`.
3. `tus_envelope_spectrum.csv`: exact PRF-envelope harmonic analysis for current healthy and SCA-overlay protocols.
4. `reproduction_status.json`: official PySONIC, k-Wave Python, BabelBrain and auditory-control reproduction status.

## Blocked official runs

- PySONIC source was retrieved, but full import required unavailable Git-LFS lookup assets and dependency downloads timed out.
- k-Wave Python source was cloned, but import attempted a platform-binary download that did not complete.
- BabelBrain was cloned and statically audited; full execution requires MRI/CT/ZTE data and a configured GPU backend.
- These failures are recorded rather than replaced with fabricated successful runs.

## Run

```bash
source scripts/activate_arm64_env.sh
python research/dn_target_bidirectional_tus_decision_package_20260715/reproduction/scripts/run_reproductions.py
```

The figure conclusion is: current broad stimulation cannot distinguish DN from PC in scaffold space; apparent separation requires a narrow analytic proxy whose physical feasibility remains unvalidated, and the only bidirectional lookup currently available is PC-specific.
