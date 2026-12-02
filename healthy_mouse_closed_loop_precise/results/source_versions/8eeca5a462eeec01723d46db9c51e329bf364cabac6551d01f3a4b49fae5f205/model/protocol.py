"""Causal protocol on a fixed exchange clock. World coordinates are nose-positive."""
from collections import deque
from math import tau
import numpy as np


def base_speed(t, cfg):
    a,b,c,d = cfg["protocol_ms"]
    if t < a or t >= d:
        return 0.
    if t < b:
        return cfg["nominal_speed_mm_s"]*(t-a)/(b-a)
    if t >= c:
        return cfg["nominal_speed_mm_s"]*(d-t)/(d-c)
    return cfg["nominal_speed_mm_s"]


def displacement(t, amplitude, transition):
    u = max(0., min(1., t/transition))
    return amplitude*u**3*(10.+u*(-15.+6.*u))


def integer_steps(duration, dt):
    n = round(duration/dt)
    if not np.isfinite(dt) or dt <= 0 or n < 1 or abs(n*dt-duration)>1e-8:
        raise ValueError(f"Duration {duration} must span whole steps of {dt}")
    return n


class ContactTracker:
    """Accept first continuous loaded segment following sustained unloading."""
    def __init__(self, cfg, exchange):
        self.dwell = integer_steps(cfg["minimum_load_dwell_ms"],exchange)
        self.off = integer_steps(cfg["minimum_unloaded_ms"],exchange)
        self.exchange = exchange
        self.unloaded = self.off
        self.armed = True
        self.streak = 0
        self.rung = None
        self.candidate = None
        self.confirmed = []
        self.touches = []
        self.release_times = []

    def update(self, tick, body):
        if not body["contact"][0]:
            self.unloaded += 1
            if self.unloaded == self.off and not self.armed:
                self.release_times.append(tick*self.exchange)
            if self.unloaded >= self.off:
                self.armed = True
            self.streak = 0
            return None
        self.unloaded = 0
        if not self.armed:
            return None
        rung = int(body["rung_id"][0])
        if not self.streak or rung != self.rung:
            self.streak = 0
            self.candidate = dict(touch_ms=tick*self.exchange, rung=rung,
                                  x_mm=float(body["x_mm"][0]), wheel_mm=body["wheel_mm"])
            self.touches.append(self.candidate.copy())
        self.rung = rung
        self.streak += 1
        # Endpoint samples bracket an elapsed dwell, not a count of inclusive timestamps.
        if self.streak < self.dwell+1:
            return None
        self.armed = False
        event = dict(**self.candidate,confirm_ms=tick*self.exchange)
        self.confirmed.append(event)
        return event


class LocomotorRhythm:
    """A reduced spinal phase oscillator receives slow command and delayed load onset."""
    def __init__(self,cfg,step):
        self.offset = np.asarray(cfg["phase_offsets_cycles"])*tau
        self.angle = self.offset.copy()
        self.dt = step/1000
        self.hz = cfg["nominal_speed_mm_s"]/(cfg["rung_pitch_mm"]*cfg["cadence_rungs"])
        self.delay = integer_steps(cfg["contact_reset_delay_ms"],step)
        self.gain = cfg["phase_correction_fraction"]
        self.clip = cfg["phase_error_clip_rad"]
        self.coupling = cfg["phase_coupling_per_s"]
        self.pending = deque()
        self.dwell = integer_steps(cfg["minimum_load_dwell_ms"], step)
        self.release = integer_steps(cfg["minimum_unloaded_ms"], step)
        self.armed = [True]*4
        self.on_ticks = [0]*4
        self.off_ticks = [self.release]*4
        self.rung = [None]*4
        self.resets = []

    def advance(self,tick,contact,engage,feedback=True,rung_id=None):
        # The load threshold lives in the foot receptor. Unloaded flicker cannot
        # repeatedly reset the oscillator while an already accepted support continues.
        for limb, loaded in enumerate(contact):
            if not loaded:
                self.on_ticks[limb]=0
                self.off_ticks[limb]+=1
                if self.off_ticks[limb]>=self.release:
                    self.armed[limb]=True
                continue
            self.off_ticks[limb]=0
            if not self.armed[limb]:
                continue
            rod=None if rung_id is None else int(rung_id[limb])
            if self.rung[limb]!=rod:
                self.on_ticks[limb]=0
            self.rung[limb]=rod
            self.on_ticks[limb]+=1
            if self.on_ticks[limb]==self.dwell+1:
                self.armed[limb]=False
                if feedback and engage>0:
                    self.pending.append((tick+self.delay,limb))
        while self.pending and self.pending[0][0]==tick:
            due,limb=self.pending.popleft()
            if feedback and engage>0:
                error=(-self.angle[limb]+np.pi)%tau-np.pi
                correction=self.gain*max(-self.clip,min(self.clip,error))
                self.angle[limb]+=correction
                self.resets.append((due-self.delay,due,limb,correction))
        phase = self.angle-self.offset
        correction = self.coupling*np.sin(phase[0]-phase)
        self.angle = (self.angle+self.dt*(tau*self.hz*engage+correction)) % tau
