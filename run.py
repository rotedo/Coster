"""Backtest. Rules are picked on the first 8 months; the last 4 months are only for checking."""
import itertools, os, sys, datetime as dt
import numpy as np
from strategies import FAMILIES, prepare, signals

SLIP = 0.0010              # 0.10% per trade
FEE = 0.0007 * 1.18        # 0.07% open+close, plus 18% GST
COST = SLIP + FEE          # fraction of the leveraged position
TDS = 0.01                 # reported separately (tax credit, not a trading loss)
LEV, START, HOLD = 5, 1000.0, 48 * 4     # hold: 48 hours in 15m candles


def ts(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp()


TRAIN = (ts("2025-12-01"), ts("2026-08-01"))
TEST = (ts("2026-08-01"), ts("2026-12-01"))


def simulate(a15, i, side, sl, tp, be):
    """Enter at open of 15m candle i. Returns (exit_time, net move fraction, hit target)."""
    entry = a15[i, 1]
    bars = a15[i:i + HOLD]
    stop, target = entry * (1 - side * sl), entry * (1 + side * tp)
    cost_price = entry * (1 + side * COST)
    moved = False
    for t, o, h, l, c, _ in bars.tolist():
        worst, best = (l, h) if side > 0 else (h, l)
        if (worst - stop) * side <= 0:            # stop checked first
            px = o if (o - stop) * side < 0 else stop
            return t + 900, side * (px / entry - 1) - COST, False
        if (best - target) * side >= 0:
            return t + 900, tp - COST, True
        if be and not moved and side * (best / entry - 1) >= be and (c - cost_price) * side > 0:
            stop, moved = cost_price, True        # works from the next candle
    return bars[-1, 0] + 900, side * (bars[-1, 4] / entry - 1) - COST, False


def trades_for(data, feats, family, side, slmode, be, minatr, tp, btc):
    out = []
    for coin, a15 in data.items():
        f = feats[coin]
        sig = signals(f, family, side) & (f["datr"] >= minatr)
        if btc:
            sig &= f["btcst"] == side
        free = 0
        for k in np.flatnonzero(sig):
            start = f["t"][k] + 3600
            if start < max(free, TRAIN[0]) or start >= TEST[1]:
                continue
            i = int(np.searchsorted(a15[:, 0], start))
            if i >= len(a15) - HOLD or a15[i, 0] != start:
                continue
            sl = float(np.clip(slmode * f["atr"][k] / f["c"][k], 0.025, 0.05)) if slmode >= 1 else slmode
            end, net, hit = simulate(a15, i, side, sl, tp, be)
            free = end
            out.append((start, end, net, hit, tp / sl, float(np.nan_to_num(f["vr"][k])), coin, side))
    return out


def account(trades, window):
    """One trade at a time, full balance as margin, 5x. Ties: biggest volume first."""
    bal, free, peak, dd, tds = START, 0, START, 0.0, 0.0
    taken = []
    for tr in sorted(trades, key=lambda x: (x[0], -x[5])):
        start, end, net = tr[:3]
        if not (window[0] <= start < window[1]) or start < free or bal < 50:
            continue
        tds += bal * LEV * TDS
        bal += max(bal * LEV * net, -bal)
        free = end
        peak = max(peak, bal)
        dd = max(dd, 1 - bal / peak)
        taken.append(tr)
    return bal, taken, dd, tds


def stats(trades, window):
    t = [x for x in trades if window[0] <= x[0] < window[1]]
    if not t:
        return None
    net = np.array([x[2] for x in t])
    bal, taken, dd, tds = account(trades, window)
    return dict(n=len(t), win=float((net > 0).mean() * 100), hit=float(np.mean([x[3] for x in t]) * 100),
                exp=float(net.mean() * 100), rr=float(np.mean([x[4] for x in t])),
                bal=bal, taken=len(taken), dd=dd * 100, tds=tds,
                accwin=float(np.mean([x[2] > 0 for x in taken]) * 100) if taken else 0.0)


def main(data, listed_ok):
    data = dict(data)
    b = prepare(data.pop("BTC"))
    feats = {}
    for c, a in data.items():
        f = feats[c] = prepare(a)
        i = np.clip(np.searchsorted(b["t"], f["t"], side="right") - 1, 0, None)
        f["btcst"], f["btc7"] = b["st4"][i], b["chg7"][i]
    rows = []
    grid = itertools.product(FAMILIES, (1, -1, 0), (1.5, 0.04, 0.05), (0, 0.06), (0, 7), (0.10, 0.15), (False, True))
    cache = {}
    for fam, side, slm, be, atrmin, tp, btc in grid:
        sides = (1, -1) if side == 0 else (side,)
        tr = []
        for s in sides:
            key = (fam, s, slm, be, atrmin, tp, btc)
            if key not in cache:
                cache[key] = trades_for(data, feats, *key)
            tr += cache[key]
        a, b = stats(tr, TRAIN), stats(tr, TEST)
        if a and b:
            name = f"{fam} | {({1: 'long', -1: 'short', 0: 'both'})[side]} | SL {f'{slm}xATR' if slm >= 1 else f'{slm:.0%}'} | TP {tp:.0%} | C2C {f'+{be:.0%}' if be else 'no'} | dailyATR {atrmin}%+ | BTC filter {'on' if btc else 'off'}"
            rows.append((name, fam, a, b))

    # choose ONLY from the first 8 months: enough trades, profitable per trade, account not below start
    ok = [r for r in rows if r[2]["n"] >= 80 and r[2]["exp"] > 0 and r[2]["bal"] >= START]
    best = {}
    for r in sorted(ok, key=lambda r: -r[2]["exp"] * min(r[2]["n"], 300) ** 0.5):
        best.setdefault(r[1], r)
    picks = list(best.values())

    def line(name, s):
        return (f"| {name} | {s['n']} | {s['win']:.0f}% | {s['hit']:.0f}% | 1:{s['rr']:.1f} | "
                f"{s['taken']} ({s['accwin']:.0f}%) | Rs {s['bal']:,.0f} | {s['dd']:.0f}% | Rs {s['tds']:,.0f} |")

    head = ["| Setup | Signals | Win | 10% hit | RR | Account trades (win) | Rs1000 became | Max fall | TDS |",
            "|---|---|---|---|---|---|---|---|---|"]
    md = ["# Alt coin setup search", "",
          f"Coins: {len(data)} (CoinDCX filter {'applied' if listed_ok else 'NOT applied'}). "
          f"Rules tested: {len(rows)}. Passed on first 8 months: {len(ok)}.",
          f"Cost per trade: {COST * 100:.3f}% of position. 5x, full balance, one trade at a time.", "",
          "## Build period (Dec 2025 - Jul 2026), best per family", *head]
    md += [line(r[0], r[2]) for r in picks] or ["| none passed | | | | | | | | |"]
    md += ["", "## Check period (Aug - Nov 2026), same rules, not used for choosing", *head]
    md += [line(r[0], r[3]) for r in picks] or ["| none passed | | | | | | | | |"]
    good = [r for r in picks if r[3]["bal"] >= START and r[3]["exp"] > 0]
    md += ["", f"Profitable in BOTH periods: {len(good)}",
           f"Highest signal win rate among chosen rules in check period: {max([r[3]['win'] for r in picks], default=0):.0f}%"]
    md += ["", "## Closest rules, BUILD period only (for research)", *head]
    md += [line(r[0], r[2]) for r in sorted([r for r in rows if r[2]["n"] >= 80], key=lambda r: -r[2]["exp"])[:10]]
    os.makedirs("results", exist_ok=True)
    open("results/report.md", "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    from data import load
    data, listed_ok = load()
    if len(data) < 30:
        sys.exit(f"only {len(data)} coins downloaded")
    main(data, listed_ok)
