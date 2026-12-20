"""Descriptive engineering statistics of consumed conductance bins, not detected PSCs."""
from __future__ import annotations

from hashlib import sha256

import numpy as np

from .spec import finite

COMPONENTS = ("ex","in","slow")
COLUMNS = ("positive_bins","sum_peaks_nS","area_nS_ms","last_tick","sum_gap_ticks",
           "sum_squared_gap_ticks","max_peak_nS")
HOLDING_MV = -60.
REVERSALS_MV = (0., -80., 0.)
FIELDS = ("positive_bins","sum_peaks_nS","area_nS_ms","positive_bin_rate_hz",
          "mean_peak_per_positive_bin_nS","interval_mean_ms","interval_cv",
          "clamp_proxy_pC")
PORT_METRICS = tuple(f"{component}_{field}" for component in COMPONENTS for field in FIELDS)


def observe_meta(stats, *, start_ms, stop_ms):
    return dict(start_ms=start_ms,stop_ms=stop_ms,raw_columns=COLUMNS,ports=COMPONENTS,
                stats_sha256=sha256(stats.astype("<f8").tobytes()).hexdigest(),
                interval="[start,stop) for arrival ticks, (start,stop] for right-edge conductance",
                aggregation="coincident arrivals on one receptor summed at each tick",
                ex_scope="fast excitatory, including mapped synthetic EX and delivered Lat-to-VL",
                slow_scope="separate slow excitation at Lat_E_L only",
                clamp_proxy_mV=HOLDING_MV,reversals_mV=REVERSALS_MV,
                measured_EPSC_IPSC=False,biological_validation=False)


def port_endpoints(stats, groups, dt_ms, duration_ms):
    """Averages retain zeros for available receptors and NaN for non-membrane units."""
    size=len(groups["total"])
    if (stats.shape!=(size,len(COMPONENTS),len(COLUMNS)) or not np.isfinite(stats).all()
            or np.any(stats<0) or not finite(dt_ms) or not finite(duration_ms)
            or not 0<dt_ms<=duration_ms):
        raise ValueError("invalid native port observation")
    membrane=np.ones(size,dtype=bool)
    for pop in ("Ia","Skin"):
        membrane[groups[pop]]=False
    slow=np.zeros(size,dtype=bool)
    slow[groups["Lat_E_L"]]=True
    out={}
    for i,key in enumerate(COMPONENTS):
        supported=slow if key=="slow" else membrane
        count,peaks,area,last,total,squares,mx=stats[:,i,:].T
        if np.any(stats[~supported,i,:]) or np.any(count!=np.floor(count)) or np.any(
                count>round(duration_ms/dt_ms)) or np.any((peaks>0)!=(count>0)):
            raise ValueError("inconsistent port support or positive bin count")
        def ratio(n,d,ok):
            return np.divide(n,d,where=ok,out=np.full(size,np.nan))
        gaps=count-1
        avg=ratio(total,gaps,gaps>0)
        # Evaluate sample variance via integer gap moments. Negative roundoff is clamped at zero.
        numer=gaps*squares-total*total
        if np.any((gaps>=2)&(numer < -1e-12*np.maximum(1,total*total))):
            raise ValueError("inconsistent gap moments")
        variance=ratio(np.maximum(0,numer),gaps*(gaps-1),gaps>=2)
        if np.any((count>1)&(total<=0)):
            raise ValueError("non-increasing arrival clock")
        values=(count,peaks,area,count*1000./duration_ms,ratio(peaks,count,count>0),
                avg*dt_ms,ratio(np.sqrt(variance),avg,gaps>=2),
                area*(HOLDING_MV-REVERSALS_MV[i])/1000.)
        for name,v in zip(FIELDS,values):
            out[f"{key}_{name}"]=np.where(supported,v,np.nan)
    return out
