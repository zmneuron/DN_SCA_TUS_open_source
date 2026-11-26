# DN-TUS layered bounded optimization

Status date: 2026-07-16

This module defines the fail-closed optimization contract for the deep-DN TUS
workflow. It does not provide biological target values and does not authorize a
candidate model. Objectives are injected by the field, response, protocol, and
network workflows after their evidence assets pass validation.

The optimizer enforces:

- fixed layer order: field, response, protocol, network;
- explicit per-layer parameter whitelists and finite bounds;
- a shared SHA-256 snapshot of all normal V2 configuration, parameter,
  benchmark, and scaffold assets;
- at most three global-plus-local optimization rounds per layer;
- SciPy differential evolution followed by least squares;
- structured failure reasons and `failed_no_feasible_solution` when no
  admissible parameter set passes the injected objective;
- immediate failure if any frozen normal V2 asset changes during evaluation.

The normal V2 hash is captured at run start rather than hard-coded, so the
contract detects mutation during a run without treating an independently
reviewed future baseline release as corruption.
