# v54 Ratlas-LH cross-modal anatomy and PC-region proxy

This pack resolves the file-level Ratlas-LH license and audits the already downloaded
MRI/micro-CT fused head, brain, atlas and label assets. The official NITRC project
states CC BY-NC-SA 4.0.

The article reports separately averaged MRI brain and micro-CT skull templates, their
alignment into one stereotaxic template, and explicitly states that no Hounsfield-unit
calibration phantom was used. Consequently, the fused geometry is useful for research
simulation but its intensities cannot be treated as calibrated acoustic material data.

Atlas labels 4 and 5 are converted into a conservative cerebellar cortical off-target
proxy. This is more anatomy-grounded than the previous posterior-surface shell but is
not a Purkinje-cell-layer mask. Ratlas-LH has no explicit deep cerebellar nucleus labels;
Fischer-344 DN masks remain in a different atlas space without a validated transform.
