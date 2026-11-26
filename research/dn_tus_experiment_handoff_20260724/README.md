# DN-TUS real-mechanism experiment handoff

This directory is the experiment-facing handoff for preregistration
`dn-tus-real-bidirectional-20260724`.

## Contents

- `sentinel_protocol_matrix.csv`: frozen starting protocols and pressure-neighbor points.
- `required_condition_matrix.csv`: required controls by study stage.
- `acceptance_gate_matrix.csv`: machine-facing thresholds that cannot be lowered during import.
- `evidence_record_template.json`: one evidence-pack v2 record template.

The record template intentionally contains `REPLACE_*` placeholders and is not
valid input. Experimental exporters must replace every placeholder, calculate
the raw trace SHA-256, and assemble records under a manifest conforming to
`models/schemas/dn_tus_evidence_pack_v2.schema.json`.

## Required workflow

1. Verify the preregistration freeze.
2. Acquire raw traces and local acoustic dose data.
3. Assign animals to one split only.
4. Export an evidence-pack v2 manifest.
5. Import with `dnsca research import-dn-tus-data`.
6. If all seven DN54 blocks are present, run DN54 on the generated bridge directory.

No file in this directory is biological evidence.
