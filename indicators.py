"""Indicators. Every value at bar i uses only bars up to i."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as win


def resample(a, sec):
    """15m rows [t,o,h,l,c,v] -> bigger candles."""
    key = a[:, 0] // sec
    s = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    e = np.r_[s[1:], len(a)] - 1
    return np.column_stack([key[s] * sec, a[s, 1], np.maximum.reduceat(a[:, 2], s),
                            np.minimum.reduceat(a[:, 3], s), a[e, 4], np.add.reduceat(a[:, 5], s)])


def ema(x, n, alpha=None):
    k = alpha or 2 / (n + 1)
    out = np.empty(len(x))
    v = x[0]
    for i, y in enumerate(x.tolist()):
        v += k * (y - v)
        out[i] = v
    return out


def atr(h, l, c, n=14):
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    return ema(tr, n, alpha=1 / n)


def rsi(c, n=14):
    d = np.diff(c, prepend=c[0])
    up = ema(np.maximum(d, 0), n, alpha=1 / n)
    dn = ema(np.maximum(-d, 0), n, alpha=1 / n)
    return 100 * up / np.maximum(up + dn, 1e-12)


def supertrend(h, l, c, n=10, mult=3.0):
    """Returns +1 (up) / -1 (down) per bar."""
    a = atr(h, l, c, n)
    mid = (h + l) / 2
    ub, lb = (mid + mult * a).tolist(), (mid - mult * a).tolist()
    cl = c.tolist()
    d = np.ones(len(c))
    u, w, side = ub[0], lb[0], 1
    for i in range(1, len(cl)):
        u = ub[i] if ub[i] < u or cl[i - 1] > u else u
        w = lb[i] if lb[i] > w or cl[i - 1] < w else w
        if side == 1 and cl[i] < w:
            side = -1
        elif side == -1 and cl[i] > u:
            side = 1
        d[i] = side
    return d


def roll(x, n, f):
    """f over the last n bars including the current one."""
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = f(win(x, n), axis=1)
    return out


def prev(x, k=1):
    out = np.full(len(x), np.nan)
    out[k:] = x[:-k]
    return out


def align(low_t, low_sec, high_t, high_sec, values):
    """Value of the last CLOSED higher-timeframe candle at the close of each lower candle."""
    i = np.searchsorted(high_t + high_sec, low_t + low_sec, side="right") - 1
    return np.where(i >= 0, values[np.maximum(i, 0)], np.nan)
