# v56 Purkinje spatial asset audit

This package tests whether a legally reusable rat atlas can provide a spatially
separate cerebellar cortical off-target proxy after the v55 Ratlas labels 4/5
failed to distinguish transferred dentate from the broad PC-region proxy.

The WHS SD v4.01 atlas and label table are distributed under CC BY 4.0. Label 4
is the molecular cell layer of the cerebellum; label 5 is unspecified
cerebellum. Label 4 is therefore evaluated only as a conservative research
off-target region proxy. It is not treated as a Purkinje-cell-layer mask.

The Fischer-to-WHS transform is fitted only from whole-brain masks. Fischer DN
labels 197/198 and WHS cerebellar labels 4/5 are held out and cannot be used to
select or retune the transform.
