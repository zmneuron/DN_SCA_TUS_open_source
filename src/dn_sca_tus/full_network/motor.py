"""Command clocks and motor spike counts. No generated kinematics or behavioral scores."""
from __future__ import annotations

from hashlib import sha256

import numpy as np

from .backend.neural import LIMBS, MUSCLES, _check_observed, _finite, _ticks


class CommandClock:
    """Hash the actual sampled command at each neural step, including zero-order holds."""

    def __init__(self, provider, sampling, block_steps, dt_ms, *, force_neural_step=False):
        if sampling not in ("neural_step","exchange_hold") or (provider is not None and not callable(provider)):
            raise ValueError("provide a sampled command source with a known input clock")
        if not isinstance(force_neural_step, bool):
            raise ValueError("force_neural_step must be a boolean")
        self.provider = provider
        self.dt = dt_ms
        self.kind = sampling if provider is not None else "constant_zero"
        self.span = 1 if self.kind=="neural_step" or force_neural_step else block_steps
        self.calls = self.ticks = 0
        self.total = 0.
        self._expanded, self._sampled = sha256(), sha256()
        self._zero = (np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))

    def request(self, tick):
        if tick!=self.ticks:
            raise RuntimeError("command and neural clocks disagree")
        if self.provider is None:
            return self._zero
        self.calls+=1
        values=self.provider(tick*self.dt)
        if not isinstance(values,(tuple,list)) or len(values) not in (4,5):
            raise ValueError("expected phase, engagement, spindle, load and optional shear")
        return values

    def applied(self, native, engagement):
        row = native.astype("<f8",copy=False).tobytes()+np.asarray([engagement],dtype="<f8").tobytes()
        self._sampled.update(row)
        self._expanded.update(row*self.span)
        self.ticks += self.span
        self.total += float(engagement)*self.span

    def receipt(self,end_tick):
        if self.ticks != end_tick:
            raise RuntimeError("incomplete external input delivery")
        return self._sampled.hexdigest(),dict(
            schema="sampled-neural-commands/1", sampling=self.kind, provider_calls=self.calls,
            dt_ms=self.dt, ticks=self.ticks, held_steps=self.span,
            engagement_integral_ms=self.total*self.dt, expanded_sha256=self._expanded.hexdigest(),
            columns=["phase_rad[4]","spindle[4,4]","load[4]","shear[4]","engagement"],
            sampling_convention="left_edge_zero_order_hold", layout="time-major little-endian float64",
            applied_scope="sampled commands before internal rhythm and afferent transforms",
            substep_coverage_verified=False, generated_feedback=False)


class MotorRecorder:
    """One row per completed exchange block, validated against all motor GID events."""

    def __init__(self,blocks,steps,retain):
        self.blocks = blocks
        self.steps = steps
        self.rows = np.empty((blocks,4,4,8),dtype="<i4") if retain else None
        self.current = np.zeros((4,4,8),dtype=np.int64)
        self.totals = np.zeros((4,4),dtype=np.int64)
        self._digest = sha256()
        self._tick_digest = sha256()
        self._span = None
        self._elapsed = 0
        self.done = 0

    def consume(self,pools,units,span):
        if (type(span) is not int or span < 1 or self._elapsed + span > self.steps
                or self._span not in (None, span)):
            raise RuntimeError("unexpected native motor counter interval")
        if (pools.shape!=(4,4) or units.shape!=(4,4,8) or pools.dtype.kind not in "iu"
                or units.dtype.kind not in "iu" or np.any(units<0) or np.any(units>span)
                or not np.array_equal(units.sum(axis=-1),pools)):
            raise RuntimeError("inconsistent native motor pool and unit counters")
        self._span = span
        self._elapsed += span
        if span == 1 and units.any():
            active = np.flatnonzero(units)
            tick = self.done * self.steps + self._elapsed
            codes = tick * 128 + active
            self._tick_digest.update(codes.astype("<i8").tobytes())
        self.current+=units

    def complete(self,block):
        if block!=self.done or self._elapsed != self.steps or np.any(self.current>self.steps):
            raise RuntimeError("inconsistent motor observation window")
        self._digest.update(self.current.astype("<i4").tobytes())
        self.totals+=self.current.sum(axis=-1)
        if self.rows is not None:
            self.rows[block]=self.current
        self.current.fill(0)
        self._elapsed = 0
        self.done+=1

    def receipt(self,events,motor_gids,exchange_ms):
        if (self.done != self.blocks or motor_gids.shape!=(128,)
                or not np.array_equal(np.diff(motor_gids),np.ones(127))):
            raise RuntimeError("unexpected motor roster or incomplete observation")
        valid=(events[:,1]>=motor_gids[0]) & (events[:,1]<=motor_gids[-1])
        motor=events[valid]
        if len(motor)!=self.totals.sum() or (len(motor) and
                (np.any(motor[:,0]<=0) or np.any(motor[:,0]>self.steps*self.blocks))):
            raise RuntimeError("motor events outside observed bins")
        # Count the exported event list independently, in bounded chunks.
        blocks=(motor[:,0]-1)//self.steps
        local=motor[:,1]-motor_gids[0]
        if self._span == 1:
            codes = motor[:, 0].astype(np.int64)*128 + local
            if sha256(codes.astype("<i8").tobytes()).digest() != self._tick_digest.digest():
                raise RuntimeError("per-tick motor GID counters disagree with event raster")
        recomputed=sha256()
        for first in range(0,self.blocks,2048):
            stop=min(self.blocks,first+2048)
            left,right=np.searchsorted(blocks,[first,stop])
            code=(blocks[left:right]-first)*128+local[left:right]
            counts=np.bincount(code,minlength=(stop-first)*128).astype("<i4")
            recomputed.update(counts.tobytes())
        if recomputed.digest()!=self._digest.digest():
            raise RuntimeError("motor block or GID counters disagree with event raster")
        return dict(schema="motor-spike-blocks/2", limbs=LIMBS, muscles=MUSCLES,
                    counter_resolution_steps=self._span, per_tick_counts_verified=self._span == 1,
                    blocks=self.blocks, block_ms=exchange_ms, units_per_pool=8,
                    motor_gid_start=int(motor_gids[0]), spike_count=len(motor), pools=self.totals.tolist(),
                    units_sha256=self._digest.hexdigest(), layout="block,limb,muscle,unit little-endian int32",
                    verified_from_raster=True, interval="(block_start,block_stop]",
                    first_available_ms=exchange_ms, last_available_ms=exchange_ms*self.blocks,
                    body_connected=False, behavioral_prediction=False, feedback_generated=False,
                    neuromuscular_delay_ms=None, biological_validation=False)


def causal_motor_handoff(units, *, block_ms, additional_delay_ms):
    """Prepare an engineering drive at block starts. Return all still-pending complete blocks.

    Delay must be explicitly supplied, even for the no-extra-delay control.
    No implicit rounding to a shorter lag or use of a current block's future spikes.
    """
    _check_observed(units)
    data=np.asarray(units)
    if (data.ndim!=4 or not data.shape[0] or data.shape[1:]!=(4,4,8)
            or data.dtype.kind not in "iu" or np.any(data<0)):
        raise ValueError("expected nonnegative motor counts for complete exchange blocks")
    _ticks(block_ms,block_ms)
    if not _finite(additional_delay_ms) or additional_delay_ms<0:
        raise ValueError("invalid additional motor handoff delay")
    extra=0 if additional_delay_ms==0 else _ticks(additional_delay_ms,block_ms)
    n=max(0,len(data)-1-extra)
    stream=np.zeros_like(data)
    if n:
        stream[1+extra:]=data[:n]
    pending=data[n:].copy()
    return stream,pending
