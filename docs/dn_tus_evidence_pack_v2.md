# DN-TUS evidence-pack v2

`evidence-pack v2` is the only new import path intended for real-mechanism
calibration. It does not accept synthetic proxies, metadata-only records, missing
raw traces, unknown cell identity, or animal-level split leakage.

## Import

```bash
dnsca research import-dn-tus-data \
  --manifest /path/to/manifest.json \
  --output-dir research/imported/<pack_id>
```

The importer validates the manifest, verifies every trace and local license
file by SHA-256, copies them into an immutable pack, and writes:

- `normalized_manifest.json`
- `hash_inventory.json`
- `import_report.json`
- `raw/<record_id>/<trace-file>`
- `dn54_data_pack/templates/*.csv` when DN54 block assets are supplied

Successful import proves data-contract compliance only. Formal biological
claims remain blocked until DN54-DN59, acoustic, confound, mechanism, paired
network, SCA, and independent-validation gates pass.

## Stage profiles

- `ex_vivo`: requires all-off, sham, and direct-focus conditions. Formal packs
  require all three DN cell types, at least ten cells and five animals per type,
  and at least two direct parameter sets per type.
- `in_vivo`: requires the full direct, sensory, off-focus, combined, sham, and
  safety-sentinel matrix.
- `sca`: requires paired normal and SCA states plus direct, sham, sensory, and
  two off-focus controls.

Animals are assigned once to `discovery`, `validation`, or `independent`; cells
from one animal cannot cross those splits.

An integrated formal pack may additionally provide the seven `dn54_blocks`.
Only when all seven blocks are present does `import_report.json` set
`formal_dn54_input_allowed=true`; the resulting `dn54_data_pack` directory can
be passed directly to `dnsca extension run dn54 --input ...`.

The machine-readable contract is
`models/schemas/dn_tus_evidence_pack_v2.schema.json`.
