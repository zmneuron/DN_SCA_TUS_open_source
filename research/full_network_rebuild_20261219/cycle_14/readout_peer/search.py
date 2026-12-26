"""Find an exact-zero interaction whose literal left-to-right sum has two signs."""
import itertools
import math


def witness(high=31):
    # Multiplying each gap by 50 yields 5..30 ms on the 0.1-ms neural grid.
    # Alternating gaps give identical adjacent CV2 terms within each cell.
    options = [(a, b) for a in range(1, 7) for b in range(a, 7)]

    def cv2(pair, k):
        a, b = pair
        x = 2 * (b - a) / (b + a)
        acc = 0.0
        for _ in range(k - 2):
            acc += x
        return acc / (k - 2)

    def residual(x, y):
        return (y - x) - y + x

    trials = 0
    for a, b in itertools.product(options, repeat=2):
        x, y = cv2(a, high), cv2(b, high)
        r = residual(x, y)
        if not r:
            continue
        for c, d in itertools.product(options, repeat=2):
            trials += 1
            u, v = (x + cv2(c, 3)) / 2, (y + cv2(d, 3)) / 2
            q = residual(u, v)
            if q * r < 0:
                assert math.fsum([v, -u, -v, u]) == math.fsum([y, -x, -y, x]) == 0.0
                return dict(high=high, dd_high=a, du_high=b, dd3=c, du3=d, signed3=q,
                            signed_high=r, terms_at_3=[u, v], terms_at_high=[x, y],
                            second_cell_trials=trials)
    raise AssertionError("no example in this range")


if __name__ == "__main__":
    for high in [11, 31]:
        print(witness(high))
