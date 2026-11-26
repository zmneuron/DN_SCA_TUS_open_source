# v52 navigation shifted-field file gate

This pack verifies the software contract for file-backed navigation sensitivity fields.

The files under `fixtures/` are deterministic synthetic validation fixtures only. They
must never be interpreted as rat anatomy, registered DN/PC masks, calibrated pressure,
experimental navigation evidence, or a formal acoustic field. Their only purpose is to
prove that the validator recomputes metrics from HDF5, verifies hashes and solver-run
manifests, requires all preregistered directions at 1 mm and 3 mm, and rejects array-roll
or metadata-only substitutes.

No current real rat DN shifted-field manifest is present. Formal candidate promotion and
direct-DN parameter optimization therefore remain blocked.
