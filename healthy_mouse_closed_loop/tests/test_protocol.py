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
