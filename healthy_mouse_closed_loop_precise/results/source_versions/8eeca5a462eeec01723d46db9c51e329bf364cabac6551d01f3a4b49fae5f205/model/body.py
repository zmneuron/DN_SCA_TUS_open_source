"""Four reduced limbs, muscle twitches and loaded tangential wheel. LF/RF/LH/RH."""
from collections import deque
from ctypes import CDLL, POINTER, c_double, c_int
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile

import numpy as np


HERE = Path(__file__).resolve().parent
PARAMETER_NAMES = """pitch_m bar_radius_m pad_radius_m pivot_height_m fore_hind_spacing_m
neutral_length_m elbow_radial_lever_m swing_inertia_kg_m2 elbow_inertia_kg_m2
swing_stiffness_Nm_rad elbow_stiffness_Nm_rad swing_damping_Nms_rad elbow_damping_Nms_rad
limb_effective_mass_kg gravity_m_s2 swing_arm_m elbow_arm_m swing_max_force_N
elbow_max_force_N optimal_fiber_length_m length_width_fraction max_shortening_lengths_s
contact_stiffness_N_m contact_damping_Ns_m friction_mu friction_speed_m_s
wheel_effective_mass_kg servo_tau_s motor_reference_Hz units_per_pool nm_delay_ms
excitation_tau_s twitch_tau_s emg_fast_tau_s emg_slow_tau_s emg_envelope_tau_s
load_threshold_N load_norm_N shear_norm_N spindle_rest spindle_length_gain_per_m
spindle_speed_gain_s_m max_joint_angle_rad pad_half_flat_m""".split()
PTR = POINTER(c_double)
LIMBS = ("left_fore", "right_fore", "left_hind", "right_hind")
MUSCLES = ("protractor", "retractor", "flexor", "extensor")


def pointer(array):
    return array.ctypes.data_as(PTR)


@lru_cache(maxsize=1)
def _kernel():
    # Compile only the supplied C source. Cache is private to the current Unix user.
    src = HERE / "body_kernel.c"
    tag = sha256(src.read_bytes() + platform.machine().encode()).hexdigest()[:20]
    cache = Path(tempfile.gettempdir()) / f"rung_body_{os.getuid()}"
    cache.mkdir(mode=0o700, exist_ok=True)
    binary = cache / f"{tag}.so"
    if not binary.exists():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            out = Path(tmp) / "body.so"
            subprocess.run(["cc", "-std=c99", "-O2", "-shared", "-fPIC", str(src), "-lm", "-o", str(out)], check=True)
            os.replace(out, binary)
    kernel = CDLL(str(binary))
    kernel.body_step.argtypes = [PTR, PTR, PTR, PTR, PTR, c_double, c_int, c_double, c_int]
    kernel.body_observe.argtypes = [PTR, PTR, PTR, PTR, c_int]
    kernel.body_step.restype = kernel.body_observe.restype = None
    return kernel


class Body:
    """One causal forward step receives new integer pool counts and apparatus command.

    Wheel command is positive tailward; global wheel position, instantaneous speed and
    x position are positive noseward. Quantities returned by observe() are snapshots.
    """

    def __init__(self, dt_ms=0.25, parameters=None, single_joint=False):
        defaults = json.loads((HERE / "body_parameters.json").read_text())["values"]
        defaults.update(parameters or {})
        if set(defaults) != set(PARAMETER_NAMES):
            raise ValueError("Unknown or missing body parameter")
        self.single_joint = bool(single_joint)
        self.parameters = defaults
        self.dt_ms = float(dt_ms)
        self._p = np.array([defaults[k] for k in PARAMETER_NAMES], dtype=np.float64)
        if not np.all(np.isfinite(self._p)) or np.any(self._p[:-1] <= 0) or self._p[-1] < 0:
            raise ValueError("Expected positive finite body parameters")
        if not 0 < self.dt_ms <= 0.5 or defaults["units_per_pool"] != int(defaults["units_per_pool"]):
            raise ValueError("Expected 0 < dt_ms <= 0.5 and whole representative unit count")
        self._delay_steps = self._steps(defaults["nm_delay_ms"])
        self._state = np.zeros((4, 24))
        # Rest the pad tangent to the initially aligned rung when neutral geometry overlaps.
        clearance = defaults["pivot_height_m"] - defaults["bar_radius_m"] - defaults["pad_radius_m"]
        lift = (defaults["neutral_length_m"] - clearance) / defaults["elbow_radial_lever_m"]
        self._state[:1 if self.single_joint else 4,1] = np.clip(lift, 0, defaults["max_joint_angle_rad"])
        self._wheel = np.zeros(2)
        self._out = np.zeros((4, 33))
        self._empty = np.zeros((4,4))
        self._clock = 0
        self._events = deque()
        self._lib = _kernel()
        self._ps, self._pw, self._pp, self._po = map(pointer, (self._state,self._wheel,self._p,self._out))
        self._lib.body_observe(self._ps,self._pw,self._pp,self._po,self.single_joint)

    def _steps(self, ms):
        n = round(ms / self.dt_ms)
        if n <= 0 or abs(n*self.dt_ms - ms) > 1e-8:
            raise ValueError("Duration must span a positive integer number of physics steps")
        return n

    def observe(self):
        out = self._out
        return {
            "time_ms": self._clock*self.dt_ms,
            "x_mm": out[:,0].copy(), "z_mm": out[:,1].copy(),
            "rung_id": out[:,2].astype(np.int64), "load_N": out[:,3].copy(), "shear_N": out[:,4].copy(),
            "contact": out[:,5].astype(bool),
            "muscle_length_mm": out[:,6:10].copy(), "muscle_speed_mm_s": out[:,10:14].copy(),
            "muscle_force_N": out[:,14:18].copy(), "emg": out[:,18:22].copy(),
            "emg_raw": out[:,26:30].copy(), "spindle": out[:,22:26].copy(),
            "load": np.minimum(1.,out[:,3]/self.parameters["load_norm_N"]),
            "shear": np.clip(out[:,4]/self.parameters["shear_norm_N"],-1,1),
            "normal_N": out[:,30].copy(), "slip_mm_s": out[:,31].copy(), "surface_friction_N": out[:,32].copy(),
            "q_rad": self._state[:,:2].copy(), "activation": self._state[:,8:12].copy(),
            "wheel_mm": float(self._wheel[0]*1000), "wheel_v_mm_s": float(self._wheel[1]*1000),
        }

    def advance(self, duration_ms, counts, wheel_speed_mm_s):
        n = self._steps(duration_ms)
        counts = np.asarray(counts)
        if counts.shape != (4,4) or counts.dtype.kind not in "ui" or counts.min() < 0:
            raise ValueError("Expected (4,4) nonnegative integer newly emitted MN spike counts")
        if not np.isfinite(wheel_speed_mm_s):
            raise ValueError("Wheel speed must be finite")
        if counts.any():
            self._events.append((self._clock+self._delay_steps, counts.astype(np.float64)))
        stop = self._clock+n
        while self._clock < stop:
            arrived = self._empty
            if self._events and self._events[0][0] == self._clock:
                _, arrived = self._events.popleft()
            end = min(stop,self._events[0][0]) if self._events else stop
            self._lib.body_step(self._ps,self._pw,self._pp,pointer(arrived),self._po,
                                self.dt_ms/1000,end-self._clock,-float(wheel_speed_mm_s)/1000,self.single_joint)
            self._clock = end
        return self.observe()


def rhythm_drive(phase_cycles):
    """Synthetic benchmark motor firing rate (Hz per unit); no access to body state."""
    angle = 2*np.pi*np.asarray(phase_cycles)+0.35
    wave = np.stack([np.cos(angle), -np.cos(angle), -np.sin(angle), np.sin(angle)],axis=-1)
    return 8.+72.*np.maximum(wave,0)
