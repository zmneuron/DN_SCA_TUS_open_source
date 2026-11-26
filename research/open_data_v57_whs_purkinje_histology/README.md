# v57 WHS-linked rat parvalbumin histology audit

This evidence pack audits four open Sprague-Dawley rat parvalbumin histology
datasets and their derived QUINT/Nutil outputs.

The current public object tables were quantified against WHS Rat v2. The newer
raw-image dataset includes VisuAlign anchoring JSON files targeting
`WHS_Rat_v4_39um.cutlas` for the same four animals. These assets establish that
WHS v4 reprocessing is technically possible, but they are not interchangeable:
the v2 object tables cannot be relabeled as v4 coordinates.

Parvalbumin staining is not Purkinje-cell specific. Objects assigned to the
cerebellar molecular and deeper/granule regions therefore remain a broad
cellular trend constraint and cannot define a Purkinje soma-layer mask.
