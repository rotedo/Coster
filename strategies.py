"""Signals on 1h candles, direction from 4h Supertrend + 1D EMA. side: +1 long, -1 short."""
import numpy as np
from indicators import resample, ema, atr, rsi, supertrend, roll, prev, align

FAMILIES = ["pullback", "breakout", "flip", "squeeze", "vwap", "exhaustion", "momentum", "pumpfail", "rsiturn"]


def prepare(a15):
    h1, h4, d1 = (resample(a15, s) for s in (3600, 14400, 86400))
    t, o, h, l, c, v = h1.T
    st4 = align(t, 3600, h4[:, 0], 14400, supertrend(h4[:, 2], h4[:, 3], h4[:, 4]))
    day = align(t, 3600, d1[:, 0], 86400, np.sign(d1[:, 4] - ema(d1[:, 4], 20)))
    datr = align(t, 3600, d1[:, 0], 86400, atr(d1[:, 2], d1[:, 3], d1[:, 4]) / d1[:, 4] * 100)
    tp = (h + l + c) / 3
    vwap = roll(tp * v, 24, np.sum) / np.maximum(roll(v, 24, np.sum), 1e-12)
    sd = roll(c, 20, np.std) / c
    return dict(t=t, o=o, h=h, l=l, c=c, st4=st4, day=day, datr=datr, vwap=vwap,
                e9=ema(c, 9), e21=ema(c, 21), rsi=rsi(c), atr=atr(h, l, c),
                st1=supertrend(h, l, c), vr=v / np.maximum(prev(roll(v, 20, np.mean)), 1e-12),
                hh=prev(roll(h, 48, np.max)), ll=prev(roll(l, 48, np.min)),
                tight=prev(sd) / np.maximum(prev(roll(np.nan_to_num(sd, nan=1.0), 120, np.median)), 1e-12),
                chg=(c / prev(c, 24) - 1) * 100,
                chg7=(c / prev(c, 168) - 1) * 100,
                lo12=roll(l, 12, np.min), hi12=roll(h, 12, np.max))


def signals(f, family, side):
    """Boolean array: setup complete at the close of this 1h candle."""
    s = side
    c, o = f["c"], f["o"]
    trend = (f["st4"] == s) & (f["day"] == s)
    green = (c - o) * s > 0
    above = lambda x: (c - x) * s > 0
    was_below = lambda x: (prev(c) - prev(x)) * s <= 0
    if family == "pullback":      # dip to EMA21, close back over EMA9
        touched = (f["lo12"] <= f["e21"]) if s > 0 else (f["hi12"] >= f["e21"])
        return trend & touched & green & above(f["e9"]) & was_below(f["e9"]) & ((f["rsi"] - 50) * s > 0)
    if family == "breakout":      # 48h high/low break with volume
        level = f["hh"] if s > 0 else f["ll"]
        return trend & above(level) & was_below(level) & (f["vr"] > 2)
    if family == "flip":          # 1h Supertrend flips back into the 4h trend
        return trend & (f["st1"] == s) & (prev(f["st1"]) == -s) & (f["vr"] > 1.2)
    if family == "squeeze":       # quiet range, then a loud candle out of it
        return trend & (f["tight"] < 0.7) & green & (f["vr"] > 2.5) & above(f["e21"])
    if family == "vwap":          # VWAP cross with EMA9/21 agreeing
        return trend & above(f["vwap"]) & was_below(f["vwap"]) & ((f["e9"] - f["e21"]) * s > 0) & (f["vr"] > 1.5)
    if family == "exhaustion":    # big 24h move against us, then 1h turns (counter-trend)
        return (f["chg"] * -s > 15) & (f["st1"] == s) & (prev(f["st1"]) == -s)
    if family == "momentum":      # already strong over 7 days vs BTC, new 48h break
        level = f["hh"] if s > 0 else f["ll"]
        return trend & ((f["chg7"] - f["btc7"]) * s > 15) & above(level) & was_below(level)
    if family == "pumpfail":      # 20%+ move against us in 24h, then VWAP is lost (counter-trend)
        return (f["chg"] * -s > 20) & green & above(f["vwap"]) & was_below(f["vwap"])
    if family == "rsiturn":       # RSI leaves the extreme zone in trend direction
        line = 50 - s * 20
        return trend & ((f["rsi"] - line) * s > 0) & ((prev(f["rsi"]) - line) * s <= 0)
    raise ValueError(family)
