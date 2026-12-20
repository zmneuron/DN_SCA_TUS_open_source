from hashlib import sha256

import numpy as np
import pytest

from scripts.research import check_network_entry as audit


@pytest.mark.parametrize("h",[.1,.05,.025])
def test_fractional_drive_exact_end_before_right_edge(h):
    x, p=audit.gate_plan("partial_gate", h)
    assert x["gate_onsets"] == 7 and x["on_ms"] == 7*1.15625
    assert x["pending_events_per_cell"] == 1 and max(p)==round(20/h)
    assert x["pending_peak_nS_per_cell"]==pytest.approx(.01*(h-.00625))
    assert x["continuous_time_centroid_ms"]==pytest.approx(.0875+3*3.125+1.15625/2)
    assert sum(p.values())==pytest.approx(.01*x["on_ms"])
    assert x["integrated_peak_centroid_ms"] < x["scheduled_peak_centroid_ms"]


def test_right_endpoint_motor_event_must_be_deferred_one_or_two_blocks():
    events=np.array([[1,2400],[5,2416],[10,2527],[15,2401],[20,2416]])
    units=np.zeros((4,128),dtype="<i4")
    units[0,[0,16]]=1
    units[1,127]=1
    units[2,1]=1
    units[3,16]=1
    units=units.reshape(4,4,4,8)
    m=dict(units_sha256=sha256(units).hexdigest(),spike_count=5,pools=units.sum((0,3)))
    assert np.array_equal(audit.motor_trace(events,m,5,4)[0],units)
    assert audit.test_handoff(units,events,m,5,4)==[1,2]
    with pytest.raises(ValueError):
        audit.test_handoff(units,events,m,5,4,{"handoff0":units,"pending0":units[-1:]})


def test_no_silent_identity_and_nan_coercion():
    x=np.array([1.,2.,np.nan])
    with pytest.raises(ValueError):
        audit.verify_vector(x, np.array([1.,2.,0.]),"m")
    with pytest.raises(ValueError):
        audit.verify_vector(x, np.array([1.,2.000000001,np.nan]),"m")
