"""Audit accounting on static, positive, fixed-delay MP projections."""
import numpy as np

from scripts.research.network_spike_support import require, validate_events


def contact_window(events, degrees, lag, start, stop):
    """Spike interval (start, stop], arrival interval [start, stop).

    Inventory just before consuming step q consists of every spike through q
    scheduled at or after q. It includes spikes at q, which are not part of
    a new measurement starting there. All times here are raw integer ticks.
    """
    require(all(type(q) is int for q in (lag, start, stop)) and lag > 0
            and 0 <= start < stop < (1 << 63)-lag, "invalid contact clock")
    require(isinstance(degrees, np.ndarray) and not np.ma.isMaskedArray(degrees)
            and degrees.dtype.kind in "iu" and degrees.ndim == 1 and len(degrees)
            and (degrees >= 0).all() and int(degrees.max())*len(events) < 1 << 63,
            "invalid projection degree")
    validate_events(events, len(degrees), stop)
    t, g = events.T
    t = t.astype(np.int64)
    at = t+lag
    deg = degrees.astype(np.int64, copy=False)
    def by_source(mask):
        return np.bincount(g[mask].astype(np.int64), minlength=len(deg))*deg
    cells = np.bincount(g[t > start].astype(np.int64), minlength=len(deg))
    stock = by_source((t <= start) & (at >= start))
    generated = cells*deg
    pending = by_source(at >= stop)
    incoming = by_source((t <= start) & (at >= start) & (at < stop))
    inside = by_source((t > start) & (at < stop))
    carried = by_source((t <= start) & (at >= stop))
    arrivals = by_source((at >= start) & (at < stop))
    require(np.array_equal(arrivals, stock+generated-pending), "inventory balance by source")
    require(np.array_equal(arrivals, incoming+inside) and np.array_equal(stock, incoming+carried),
            "in-window arrival allocation")
    return dict(source_spikes=cells, projecting_spikes=cells*(deg > 0),
                start_pending=stock, generated=generated, prewindow_arrivals=incoming,
                current_arrivals=inside, still_in_flight_from_before=carried,
                arrived=arrivals, pending=pending, at_start=by_source(at == start),
                at_stop=by_source(at == stop))
