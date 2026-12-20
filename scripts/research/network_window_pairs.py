"""Integer-microsecond, within-address checks for two fixed, nested windows."""
from bisect import bisect_left, bisect_right
from math import fsum, sqrt

from scripts.research.network_spike_support import require

CUT = 120_500
END = 180_000


def check_train(train):
    require(all(type(t) is int and 0 < t <= END and (not i or t > train[i-1])
                for i, t in enumerate(train)), "invalid, duplicate or nonmonotone spike time")


def train_stats(train):
    """CV of complete ISIs (sample standard deviation), CV2 and denominator."""
    check_train(train)
    n = len(train)
    if n < 3:
        return n, None, None
    gaps = [t-s for s, t in zip(train, train[1:])]
    m = len(gaps)
    span = sum(gaps)
    # Compute the second moment with integer products, independently of the tick scorer.
    ss = m*sum(d*d for d in gaps) - span*span
    cv = sqrt(ss*m/(m-1))/span
    cv2 = fsum(abs(a-b)/(a+b) for a, b in zip(gaps, gaps[1:]))*2/(m-1)
    return n, cv, cv2


def optimum(left, right, limit):
    """Cardinality and signed crossing range over all optimal noncrossing assignments."""
    previous = [(0, 0, 0)] * (len(right)+1)
    for t in left:
        current = [(0, 0, 0)]
        for i, u in enumerate(right):
            candidates = [previous[i+1], current[i]]
            if abs(t-u) <= limit:
                count, low, high = previous[i]
                change = int(u > CUT)-int(t > CUT)
                candidates.append((count+1, low+change, high+change))
            count = max(c[0] for c in candidates)
            current.append((count, min(c[1] for c in candidates if c[0] == count),
                            max(c[2] for c in candidates if c[0] == count)))
        previous = current
    return previous[-1]


def greedy(left, right, limit):
    """Monotone earliest feasible, inclusive tolerance in integer microseconds."""
    i = j = 0
    pairs = []
    while i < len(left) and j < len(right):
        if left[i]+limit < right[j]:
            i += 1
        elif right[j]+limit < left[i]:
            j += 1
        else:
            pairs.append((left[i], right[j]))
            i += 1
            j += 1
    return pairs


def multiple(left, right, limit):
    return sum(bisect_right(right, t+limit)-bisect_left(right, t-limit) > 1 for t in left)


def decompose(left, right, limit):
    """Return counts. No match between simulations establishes a shared physical spike."""
    check_train(left)
    check_train(right)
    require(type(limit) is int and limit >= 0, "nonnegative integer tolerance required")
    a, b = bisect_right(left, CUT), bisect_right(right, CUT)
    a_late, b_late = len(left)-a, len(right)-b
    pairs = greedy(left, right, limit)
    suffix = greedy(left[a:], right[b:], limit)
    count, low, high = optimum(left, right, limit)
    require(len(pairs) == count and len(suffix) == optimum(left[a:], right[b:], limit)[0],
            "matching cardinality disagrees with dynamic program")
    inside = sum(min(t, u) > CUT for t, u in pairs)
    forward = sum(t <= CUT < u for t, u in pairs)
    backward = sum(u <= CUT < t for t, u in pairs)
    early = count-inside-forward-backward
    require(low <= forward-backward <= high, "impossible crossing allocation")
    la, ra = a-early-forward, b-early-backward
    lb, rb = a_late-inside-backward, b_late-inside-forward
    require(min(la, ra, lb, rb) >= 0 and inside <= len(suffix), "invalid residual")
    require(rb-lb+forward-backward == b_late-a_late and
            ra-la+backward-forward == b-a and
            b-a+b_late-a_late == len(right)-len(left), "count balance")
    if limit == 0:
        require(la+ra+lb+rb == len(set(left)^set(right)), "exact mismatch")
        require(lb+rb == len(set(left[a:])^set(right[b:])), "suffix mismatch")
    equal = len(left) == len(right)
    result = dict(left=len(left), right=len(right), delta=len(right)-len(left),
                  prefix_delta=b-a, suffix_delta=b_late-a_late, matched=count,
                  matched_prefix=early, matched_suffix=inside, matched_suffix_only=len(suffix),
                  unmatched=la+ra+lb+rb, unmatched_suffix_only=a_late+b_late-2*len(suffix),
                  left_early=la, right_early=ra, left_late=lb, right_late=rb,
                  crossing_forward=forward, crossing_backward=backward, net_cross=forward-backward,
                  min_net_cross=low, max_net_cross=high,
                  multiple_left=multiple(left, right, limit), multiple_right=multiple(right, left, limit),
                  multiple_net=int(low != high), same_count=int(equal),
                  rank_forward=max(0, a-b) if equal else 0, rank_backward=max(0, b-a) if equal else 0,
                  unequal_count_late_delta=0 if equal else b_late-a_late)
    require(result["rank_forward"]-result["rank_backward"]+result["unequal_count_late_delta"]
            == result["suffix_delta"], "rank balance")
    return result


def delta_on(left, right, ids, metric):
    """Cell averages and a distinct interval-weighted sensitivity contrast."""
    require(metric in (1, 2), "unknown endpoint")
    if not len(ids):
        return None, 0, 0, None
    def weighted(rows):
        weights = [rows[g][0]-metric for g in ids]
        require(min(weights) > 0 and all(rows[g][metric] is not None for g in ids), "missing support")
        return sum(weights), fsum(w*rows[g][metric] for g, w in zip(ids, weights))/sum(weights)
    na, a = weighted(left)
    nb, b = weighted(right)
    return fsum(right[g][metric]-left[g][metric] for g in ids)/len(ids), na, nb, b-a


def separate(full, shared_full, shared_late, late):
    if shared_full is None or shared_late is None:
        require(shared_full is shared_late, "mismatched common support")
        return dict(roster_full=None, window_change=None, roster_late=None, all_change=None)
    changes = (shared_full-full, shared_late-shared_full, late-shared_late)
    require(abs(fsum(changes)-(late-full)) <= 1e-12, "roster decomposition")
    return dict(roster_full=changes[0], window_change=changes[1], roster_late=changes[2],
                all_change=late-full)
