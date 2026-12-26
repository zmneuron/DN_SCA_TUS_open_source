"""Auditable charge for measured binary64 pA and integer picosecond windows.

Each finite binary64 value is an integer multiple of 2**-1074 pA. Integer
products and sums retain that scale until a separately checked export. This
is preprocessing and observation only, never an update to membrane state.
"""
import math
from numbers import Real

import numpy as np

PS_PER_MS = 10**9
_SCALE = 1 << 1074
_AREA = _SCALE * PS_PER_MS
_LIMIT_DENOMINATOR = 10**9


def _units(x):
    """Exact integer encoding. An as_integer_ratio denominator is always 2**k."""
    if isinstance(x, bool) or not isinstance(x, Real) or not math.isfinite(x):
        raise ArithmeticError("invalid current or charge measurement")
    num,den=float(x).as_integer_ratio()
    return num << (1075-den.bit_length())


def _checked(error, scale, label):
    if abs(error)*_LIMIT_DENOMINATOR > scale:
        raise ArithmeticError(f"{label} exceeds absolute 1e-9 bound")
    return error / scale


def _export(area, label):
    try:
        x=area/_AREA
    except OverflowError as exc:
        raise ArithmeticError(f"{label} cannot be represented as binary64") from exc
    _checked(_units(x)*PS_PER_MS-area,_AREA,label)
    return x


def charge(values, dt_ps):
    """Signed integral in pA ms on the declared clock, rounded only at export."""
    return _export(sum(map(_units,values))*dt_ps,"charge representation (pA ms)")


def means(values, start, sample, step, count):
    """Overlap integration with no use of samples outside the requested interval."""
    out=np.empty(count,dtype="<f8")
    raw=actual=0
    t=start
    for i in range(count):
        end=t+step
        area=0
        first=t//sample
        while t<end:
            j=t//sample
            next_edge=min(end,(j+1)*sample)
            area+=_units(values[j])*(next_edge-t)
            t=next_edge
        # Preserve signed zero on unsplit samples. For split bins round the
        # exact weighted sum once, without changing other bins to close a sum.
        out[i]=values[first] if j==first else area/(_SCALE*step)
        mass=_units(out[i])*step
        _checked(mass-area,_SCALE*step,"bin mean (pA)")
        raw+=area
        actual+=mass
    _checked(actual-raw,_AREA,"rebinned waveform integral (pA ms)")
    reported=_export(actual,"waveform integral representation (pA ms)")
    _checked(_units(reported)*PS_PER_MS-raw,_AREA,"reported vs recorded integral (pA ms)")
    return out


def _legacy(values, step, components):
    # Keep the prior two-round comparison as a separate diagnostic. On overflow
    # there is no representable legacy result, so it cannot count as a pass.
    try:
        diff=math.fsum(values)*step-math.fsum(components)
    except OverflowError:
        return None
    return diff if math.isfinite(diff) else None


def delivery_balance(received, excluded, native, info, pending, dt_ps, dt_ms):
    """Compare four native scalars, both sums and the schedule to exact clocks."""
    groups=("applied","refractory_excluded")
    keys={k+"_"+label+"_pA_ms" for k in groups for label in ("inward","absolute")}
    if set(native)!=keys:
        raise ArithmeticError("unexpected native current charge fields")
    errors={}
    def check(source,key,mass):
        errors[key]=_checked(_units(source[key])*PS_PER_MS-mass,_AREA,key)
    check(info,"pending_outward_pA_ms",sum(map(_units,pending))*dt_ps)
    result={}
    diagnostic={}
    for kind,values in (("inward",received),("absolute",np.abs(received))):
        suffix="_"+kind+"_pA_ms"
        scheduled="scheduled"+suffix
        total=sum(map(_units,values))*dt_ps
        reference=_export(total,scheduled)
        if kind=="inward":
            check(info,scheduled,total)
            reported=info[scheduled]
        else:
            result[scheduled]=reported=reference
        components=[]
        for mask,group in enumerate(groups):
            key=group+suffix
            check(native,key,sum(map(_units,values[excluded==mask]))*dt_ps)
            if kind=="absolute" and native[key]<0:
                raise ArithmeticError("negative absolute waveform charge")
            components.append(native[key])
        # Independent of order and rounding of each exported group. The original
        # four scalars stay in the receipt and are checked before recombination.
        balance=total-sum(map(_units,components))*PS_PER_MS
        name="charge_balance_residual_pA_ms" if kind=="inward" else "absolute_charge_residual_pA_ms"
        result[name]=_checked(balance,_AREA,name)
        previous=_legacy(values,dt_ms,components)
        try:
            gap=reported-math.fsum(components)
        except OverflowError:
            gap=None
        diagnostic[kind]=dict(legacy_residual_pA_ms=previous,
                              legacy_passed=previous is not None and abs(previous)<=1.e-9,
                              rounded_export_gap_pA_ms=gap,
                              rounded_export_passed=gap is not None and abs(gap)<=1.e-9)
    result["charge_audit"]=dict(
        schema="waveform-integer-picosecond-audit/1",step_ps=dt_ps,absolute_tolerance_pA_ms=1.e-9,
        balance_rule="exact received integral minus exact sum of two raw binary64 group reports",
        report_minus_exact_pA_ms=errors,rounded_comparisons=diagnostic)
    return result
