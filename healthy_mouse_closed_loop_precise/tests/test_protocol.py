import unittest
import numpy as np
from model.protocol import ContactTracker,displacement,integer_steps

class TestProtocol(unittest.TestCase):
    def test_touch_and_confirm_have_distinct_clocks(self):
        c=ContactTracker(dict(minimum_load_dwell_ms=2,minimum_unloaded_ms=8),.5)
        b=dict(contact=[True],rung_id=[11],x_mm=[-1.5],wheel_mm=-3.)
        for tick in range(1,5):
            self.assertIsNone(c.update(tick,b))
        e=c.update(5,b)
        self.assertEqual((e['touch_ms'],e['confirm_ms']),(.5,2.5))
        for i in range(6,80):
            if i==22:b['contact']=[False]
            if i==28:b['contact']=[True]
            self.assertIsNone(c.update(i,b))
    def test_command_position_integral(self):
        for amp in [-3.,0.,3.]:
            path=[displacement(t,amp,100) for t in np.arange(-5,110,.5)]
            self.assertAlmostEqual(sum(np.diff(path)),amp)
        with self.assertRaises(ValueError):
            integer_steps(.5,.12)

class TestFeedbackTiming(unittest.TestCase):
    def test_one_confirmed_reset_despite_grazes(self):
        from model.protocol import LocomotorRhythm
        from model.run import CONFIG
        import json
        cfg=json.loads(CONFIG.read_text())
        osc=LocomotorRhythm(cfg,.25)
        for tick in range(120):
            state=np.array([tick in (1,3) or (8<=tick<30) or (34<=tick<47) or tick>=84, False,False,False])
            osc.advance(tick,state,1.,rung_id=[9,0,0,0])
        self.assertEqual([(a,b,k) for a,b,k,_ in osc.resets],[(16,40,0),(92,116,0)])
