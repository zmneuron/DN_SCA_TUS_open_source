# Reproduction report

## Protocol

`scripts/run_reproductions.py` runs a common Python/NEST protocol on:

- DBBS `dcn_p` and `dcn_i` EGLIF parameters from `dbbs-lab/cerebellar-models`.
- The current project's normal DN_E and DN_I calcium-extended EGLIF parameters,
  with frozen normal currents applied.

The protocol includes an I–F sweep and a controlled inhibition-release/rebound assay.
It also compares DBBS's DCN network configuration against the current BSB configuration.

## Reproduction status

| Candidate | Result | Interpretation |
|---|---|---|
| `dbbs-lab/cerebellar-models` | completed | Static dcn_p/dcn_i configuration and single-cell protocols run in the current NEST environment. |
| `dbbs-lab/cereb-nest` | partial | Historical `Check_Models.py` fails because its old `volume_transmitter_alberto` and synapse API are not available in NEST 3.9; EGLIF cell protocols run through the compatible current module. |
| `ModelDBRepository/136175` | blocked | GENESIS is not installed; source, parameters and current-injection/voltage-clamp/synaptic protocols were audited. |
| `harisorgn/dcn` | blocked | Repository targets Julia 0.6; source and detailed/reduced model entry points were audited, but Julia is not installed. |

## Key result

Under the common single-cell protocol, the DBBS reference and current normal branch
are not interchangeable. The current branch's frozen currents are therefore treated
as network calibration anchors until normal single-cell protocols are added to the
model's acceptance suite.
