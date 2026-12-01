"""Executable engineering checks for the plant; every event below is synthetic."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model.body import Body, rhythm_drive


def elbow_pulse(muscles, dt_ms=.25):
    # Off-wheel bench, clamp shoulder, neutralize gravitational torque to isolate sign.
    b = Body(dt_ms, {"pivot_height_m": .060, "gravity_m_s2": 1e-8}, single_joint=True)
    zero = np.zeros((4, 4), dtype=int)
    pulse = zero.copy()
    pulse[0,muscles] = 8
    trace = []
    for i in range(120):
        s = b.advance(.5, pulse if i == 0 else zero, 0)
        trace.append([s["time_ms"], *s["q_rad"][0], *s["muscle_force_N"][0,2:],
                      *s["emg_raw"][0,2:], *s["emg"][0,2:]])
    return np.array(trace)


class TestBody(unittest.TestCase):
    def test_isolated_elbow_pulse(self):
        a,b,c = (elbow_pulse(ids) for ids in ([2],[3],[2,3]))
        self.assertTrue(np.all(a[:4,3:] == 0))  # 2 ms physiological delay on this grid
        self.assertGreater(a[4,3],0)
        self.assertTrue(np.all(a[:,1] == 0))
        self.assertGreater(a[:,2].max(), .01)
        self.assertLess(b[:,2].min(), -.01)
        self.assertLess(abs(c[:,2]).max(), 1e-8)
        self.assertGreater(c[:,3].max(), .05)
        self.assertGreater(c[:,4].max(), .05)
        self.assertGreater(a[:,5].max(), 0)
        self.assertLess(a[:,5].min(), 0)
        np.testing.assert_array_less(-1e-15, a[:,7])
        # Peak EMG and peak force occur at distinct times with a common spike input.
        self.assertLess(np.argmax(a[:,5]), np.argmax(a[:,3]))
        refined = elbow_pulse([2], .125)
        self.assertLess(abs(a[:,2].max()/refined[:,2].max()-1),.05)

    def test_loaded_wheel_and_history(self):
        empty = np.zeros((4,4),int)
        a,b = Body(),Body()
        for _ in range(500):
            sa=a.advance(.5,empty,74.9)
            sb=b.advance(.5,empty,74.9)
        for k in ("wheel_mm","x_mm","load_N","spindle"):
            np.testing.assert_array_equal(sa[k],sb[k])
        for i in range(420):
            u=min(i*.0005/.100,1.)
            extra=2*(30*u*u*(1-u)*(1-u))/.100
            sa=a.advance(.5,empty,74.9-extra)
            sb=b.advance(.5,empty,74.9)
        self.assertAlmostEqual(sa["wheel_mm"]-sb["wheel_mm"], 2., delta=.20)
        self.assertGreater(np.linalg.norm(sa["q_rad"]-sb["q_rad"]), 1e-4)
        self.assertTrue(np.all(np.abs(sa["surface_friction_N"])<=.65*sa["normal_N"]+1e-9))
        self.assertTrue(np.all(sa["activation"]==0))
        with self.assertRaises(ValueError):
            a.advance(.4, empty, 74.9)
        with self.assertRaises(ValueError):
            a.advance(.5, empty-1,74.9)

    def test_four_paw_forward_gait(self):
        b = Body()
        phase = np.array([0,.5,.5,0])
        fraction = np.zeros((4,4))
        previous = np.zeros(4,bool)
        start = np.zeros(4,int)
        completed = np.zeros(4,int)
        for i in range(9000):
            fraction += .001*8*rhythm_drive(phase+i*.001*74.9/16.5)
            counts = fraction.astype(int)
            fraction -= counts
            s = b.advance(1,counts,74.9)
            contact = s["contact"]
            start[contact & ~previous] = i
            completed += previous & ~contact & (i-start >= 4) & (i>4000)
            previous = contact
        self.assertTrue(np.all(completed>=12), completed)
        self.assertTrue(np.isfinite(s["x_mm"]).all())
        self.assertTrue(np.max(np.abs(s["q_rad"])) <= b.parameters["max_joint_angle_rad"])
        self.assertGreater(abs(s["wheel_mm"]),600)


if __name__ == "__main__":
    unittest.main()
