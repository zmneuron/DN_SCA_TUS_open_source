# v55 Fischer344 to Ratlas-LH affine feasibility

This pack tests whether the real Fischer344 dentate labels can be moved into the
Ratlas-LH MRI/micro-CT coordinate frame without using DN or PC labels during fitting.
The transform is fitted only to whole-brain binary masks using a frozen two-resolution,
nine-parameter affine protocol.

The transferred DN labels are held out until after fitting. Their overlap with the
Ratlas cerebellar molecular/granule labels is an identifiability test, not an optimization
objective. The current result is deliberately retained as a failure: brain registration
is geometrically feasible, but the transferred DN is almost completely contained in the
broad Ratlas PC-region proxy. Thus Ratlas labels 4/5 cannot distinguish PC exposure from
DN exposure in the deep cerebellar region.

The output transform and mask are research feasibility assets only. They are not
subject-specific, landmark-validated, nonlinear or formal acoustic anatomy.
