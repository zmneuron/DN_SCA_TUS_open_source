# Current normal dentate model fact sheet

## Scope
- This review covers the normal reference only: PC–DN_E–DN_I–IO–mossy-fiber core.
- SCA parameters, TUS parameters and disease/treatment conclusions are excluded.

## Current architecture
- Registry object: `Healthy dentate-nucleus reference`; abstraction: `SWC-informed BSB scaffold with NEST enhanced-EGLIF point neurons`.
- Populations: 360 Purkinje cells, 225 DN_E cells, 149 normal-reference DN_I cells, 112 IO cells and 100 mossy-fiber parrot neurons.
- Electrophysiology: NEST enhanced EGLIF point neurons; SWC is used for scaffold/connectivity and not membrane solving.
- Morphology sources: PurkinjeCell.swc, dcn_p.swc and dcn_I.swc; dcn_I is explicitly a non-dentate-specific inhibitory proxy.

## Connectivity already present
- `dn_excitatory_to_inhibitory`: dn_excitatory_glutamatergic → dn_inhibitory_gabaergic; rule=bsb.connectivity.AllToAll; degree/affinity=0.2.
- `dn_gabaergic_to_gabaergic`: dn_inhibitory_gabaergic → dn_inhibitory_gabaergic; rule=bsb.connectivity.VoxelIntersection; degree/affinity=0.12.
- `dn_gabaergic_to_excitatory`: dn_inhibitory_gabaergic → dn_excitatory_glutamatergic; rule=bsb.connectivity.AllToAll; degree/affinity=0.15.
- `dn_inhibitory_gabaergic_to_io`: dn_inhibitory_gabaergic → io; rule=bsb.connectivity.FixedIndegree; degree/affinity=6.
- `dn_rim_excitatory_to_excitatory`: dn_excitatory_glutamatergic → dn_excitatory_glutamatergic; rule=bsb.connectivity.VoxelIntersection; degree/affinity=0.08.
- `io_to_dn_excitatory_glutamatergic`: io → dn_excitatory_glutamatergic; rule=bsb.connectivity.FixedIndegree; degree/affinity=10.
- `io_to_dn_inhibitory_gabaergic`: io → dn_inhibitory_gabaergic; rule=bsb.connectivity.FixedIndegree; degree/affinity=4.
- `io_to_purkinje`: io → purkinje_cell; rule=bsb.connectivity.FixedIndegree; degree/affinity=1.
- `io_to_io`: io → io; rule=bsb.connectivity.FixedIndegree; degree/affinity=4.
- `mossy_fibers_to_dn_excitatory_glutamatergic`: mossy_fibers → dn_excitatory_glutamatergic; rule=bsb.connectivity.FixedIndegree; degree/affinity=5.
- `mossy_fibers_to_dn_excitatory_glutamatergic_slow`: mossy_fibers → dn_excitatory_glutamatergic; rule=bsb.connectivity.FixedIndegree; degree/affinity=5.
- `mossy_fibers_to_dn_inhibitory_gabaergic`: mossy_fibers → dn_inhibitory_gabaergic; rule=bsb.connectivity.FixedIndegree; degree/affinity=5.
- `mossy_fibers_to_purkinje`: mossy_fibers → purkinje_cell; rule=bsb.connectivity.FixedIndegree; degree/affinity=35.
- `purkinje_to_dn_excitatory_glutamatergic`: purkinje_cell → dn_excitatory_glutamatergic; rule=bsb.connectivity.FixedIndegree; degree/affinity=50.
- `purkinje_to_dn_inhibitory_gabaergic`: purkinje_cell → dn_inhibitory_gabaergic; rule=bsb.connectivity.FixedIndegree; degree/affinity=35.

## Parameter provenance
- `frozen_parameters.json` is manually harmonized to target PC 50–60 Hz, DN_E 30–50 Hz, DN_I 10–20 Hz and IO 0–10 Hz.
- This is a useful software regression anchor, but it is not a substitute for protocol-level cellular validation.
- The normal scaffold and SCA scaffold are not matched connectomes; this review does not use that comparison.

## Current analysis boundary
- The public analysis currently counts H5 spike datasets and values, producing a structural summary.
- It does not currently score I–F curves, ISI/CV, burst/rebound, pause transmission, PC synchrony, short-term synaptic plasticity or cross-seed distributions.

## Immediate interpretation
- The most urgent normal-state problem is identifiability: network means can be tuned into a target band without proving cell-type, timing or synaptic realism.
- The first optimization stage should therefore add normal-state benchmarks before changing network topology.
