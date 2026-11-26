# DN-TUS open-data workspace

This workspace contains reproducibly downloaded public datasets and derived,
non-formal priors for the DN-TUS mechanism project.

## Reproduce downloads

```bash
.venv/bin/python scripts/research/fetch_dn_tus_open_datasets.py \
  --dataset dandi-000955-tfus-camkii-s1
.venv/bin/python scripts/research/fetch_dn_tus_open_datasets.py \
  --dataset dandi-001200-tfus-camkii-pv-s1-pom
.venv/bin/python scripts/research/fetch_dn_tus_open_datasets.py \
  --dataset dandi-000945-awake-s1-tfus
.venv/bin/python scripts/research/fetch_dn_tus_open_datasets.py \
  --dataset dandi-001199-s1-pom-tfus
```

Raw files are stored under `research/open_data_v3/raw/`, are read-only after
download, and are excluded from version control. File-level SHA-256 values and
repository metadata are stored in `research/open_data_v3/manifests/`.

## Reproduce audits and priors

```bash
.venv/bin/python scripts/research/audit_dn_tus_open_datasets.py
.venv/bin/python scripts/research/derive_open_tfus_spike_priors.py
.venv/bin/python scripts/research/analyze_open_tfus_response_surface.py
.venv/bin/python scripts/research/build_open_data_dn_tus_hypothesis.py
```

The audit writes the source registry, NWB/GEO metadata audit, and evidence
transfer matrix. The prior derivation uses equal 67-ms baseline, stimulation,
and early-post windows around each trial onset. Sessions containing any unit
above the 300-Hz extreme-rate threshold fail descriptive-prior QC.

Generated assets include animal/session-level PSTH bootstrap summaries,
RSU/FSU-stratified response surfaces where labels are genuinely present, a
DN non-ultrasound prior registry, an artifact audit, and a four-mechanism
selection/ablation contract.

## Run the research model

```bash
.venv/bin/dnsca run \
  --model research.open_data_dn_tus_hypothesis_v1 \
  --dry-run \
  --stimulation-config \
  assets/protocols/dn_tus/mechanistic_v3/enhancement_direct_fast_v3.json
```

The same model accepts the suppression and biphasic mechanistic-v3 protocols.
All open-data constraint assets are included in run provenance hashes.

## Evidence boundary

These assets are not formal DN subtype ultrasound evidence. S1/POm responses
may inform hypothesis-only response shapes and analysis code, while GSE184385
may rank excitatory cerebellar-nuclei expression priors. None may calibrate
`DN_E`, `DN_I_local`, or `DN_I_NO` in formal mode, and all three Tier-A counts
remain zero.
