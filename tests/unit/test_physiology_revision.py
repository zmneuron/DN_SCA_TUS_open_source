import json
from pathlib import Path

import numpy as np
import pytest

from dn_sca_tus.benchmark.physiology import matched_pc_inputs
from dn_sca_tus.benchmark.calibration import calibrate_normal_v2, calibrate_observed_protocol


@pytest.mark.parametrize("synchrony,jitter,pause", [(0.,0.,10.),(.5,4.,50.),(1.,10.,100.)])
def test_pc_input_counts_and_pause_are_actual_per_neuron_constraints(synchrony,jitter,pause):
    trains=matched_pc_inputs(synchrony=synchrony,jitter_ms=jitter,pause_ms=pause)
    assert len(trains)==20
    for train in trains:
        assert len(train)==50 and np.all(np.diff(train)>0)
        assert not np.any((train>=500.)&(train<500.+pause))


def test_impossible_pc_grid_rejected_instead_of_looping():
    with pytest.raises(ValueError): matched_pc_inputs(dt_ms=100.)


@pytest.mark.parametrize("stage", ["synapse","network"])
def test_parameter_position_is_not_a_calibration_objective(tmp_path,stage):
    result=calibrate_normal_v2(stage,tmp_path)
    assert result["status"]=="blocked_missing_observed_objective"
    assert not list(tmp_path.glob('*candidates.csv'))


def test_calibration_rejects_no_observed_response_and_keeps_budget(tmp_path):
    targets=tmp_path/'targets.json'
    targets.write_text(json.dumps({'validation_role':'training','source_ids':['engineering-test-only'],
                                   'observables':{'rate_hz':[1.,2.]}}))
    count=[]
    def fake_parameter_loss(parameters):
        count.append(parameters)
        return {'metrics':{'rate_hz':1.5}}  # No raw response: cannot produce a candidate.
    report=calibrate_observed_protocol(stage='network',output_dir=tmp_path/'fit',parameter_bounds={'weight':(.1,2.)},
        target_asset=targets,evaluate=fake_parameter_loss,max_evaluations=3)
    assert report['status']=='failed_no_observed_candidate'
    assert len(count)==3 and report['evaluation_count']==3
    assert len(report['failures'])==3
