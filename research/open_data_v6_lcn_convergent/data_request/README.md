# LCN–AUD tFUS data request package

Target source: `10.21203/rs.3.rs-8129088/v1` / `10.1101/2025.11.15.688639`.

Public-source audit on 2026-07-30 found no trial-level EEG, analysis code, or supplementary data. Europe PMC reports `hasData=N` and `hasSuppl=N` for the bioRxiv record. The manuscript states that data are available from the corresponding authors upon reasonable request.

This package defines the minimum files needed to test the reported LCN-specific versus auditory-route network effects. Receipt of these files would not establish a direct DN cellular ultrasound mechanism because the experiment contains no DN recordings.

## Requested files

- Trial-level EEG for baseline, sham, LCN and AUD conditions.
- Animal, session, condition and channel pairing table.
- Stimulation trigger timestamps and rejected-trial annotations.
- Hydrophone calibration waveforms, processing method and uncertainty.
- ERP, spectral-power and ITPC analysis scripts with environment information.
- Any exclusion log and the raw baseline-RMS values used for QC.

## Import rule

Populate `requested_data_manifest.template.json`, provide SHA-256 for every file, and keep each animal in one split only. The importer must reject missing triggers, unknown animal identity, missing condition labels, or a claimed DN cell identity.
