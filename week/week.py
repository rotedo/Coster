"""One-week walk-forward on CoinDCX futures. Rules are chosen ONLY on candles before 14 Dec 2026 (IST)."""
import json, time, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import numpy as np

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ts = lambda s: int(dt.datetime.fromisoformat(s).replace(tzinfo=IST).timestamp())
TRAIN0, WEEK0, WEEK1 = ts("2026-09-15"), ts("2026-12-14"), ts("2026-12-21")
FETCH0 = ts("2026-08-20")
COST = 0.0005 * 1.18 * 2 + 0.001 * 2          # round trip: fee+GST and slippage, both sides
CAPITAL, RISK, MAXOPEN, MAXLEV, HOLD = 10000.0, 0.02, 3, 10, 48
API = "https://api.coindcx.com/exchange/v1/derivatives/futures/data/active_instruments?margin_currency_short_name[]=USDT"
PUB = "https://public.coindcx.com/market_data/candlesticks"


def get(url):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(2 * (k + 1))
    return None


def load(pair):
    out, a, step = {}, FETCH0, 3600
    while a < WEEK1:
        b = min(WEEK1, a + 800 * step)
        d = get(f"{PUB}?pair={pair}&from={a}&to={b}&resolution=60&pcode=f")
        for k in (d.get("data", []) if isinstance(d, dict) else d or []):
            t = int(k["time"]); t = t // 1000 if t > 1e11 else t
            if t + step <= WEEK1:
                out[t] = (t, float(k["open"]), float(k["high"]), float(k["low"]), float(k["close"]), float(k["volume"]))
        a = b
    return pair, np.array([out[t] for t in sorted(out)])


def ema(x, n):
    out, a = np.empty_like(x), 2 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = out[i - 1] + a * (x[i] - out[i - 1])
    return out


def signals(a):
    """yield (name, i, side, stop_price): setup complete at close of candle i"""
    t, o, h, l, c, v = a.T
    e9, e21, e200 = ema(c, 9), ema(c, 21), ema(c, 200)
    pc = np.r_[c[0], c[:-1]]
    atr = ema(np.maximum.reduce([h - l, abs(h - pc), abs(l - pc)]), 14)
    for i in range(210, len(a)):
        for s in (1, -1):
            trend = (c[i] - e200[i]) * s > 0 and (e200[i] - e200[i - 24]) * s > 0
            green = (c[i] - o[i]) * s > 0
            ext = l[i - 5:i + 1].min() if s > 0 else h[i - 5:i + 1].max()
            stop = ext - s * 0.25 * atr[i]
            hh = h[i - 48:i].max() if s > 0 else l[i - 48:i].min()
            lv = l[i - 24:i].min() if s > 0 else h[i - 24:i].max()
            vol = v[i] / max(v[i - 20:i].mean(), 1e-12)
            touched = (l[i - 5:i + 1] <= e21[i - 5:i + 1]).any() if s > 0 else (h[i - 5:i + 1] >= e21[i - 5:i + 1]).any()
            if trend and green and touched and (c[i] - e9[i]) * s > 0 and (c[i - 1] - e9[i - 1]) * s <= 0:
                yield "pullback", i, s, stop
            if trend and vol > 2 and (c[i] - hh) * s > 0 and (c[i - 1] - hh) * s <= 0:
                yield "breakout", i, s, c[i] - s * 1.5 * atr[i]
            wick = l[i] if s > 0 else h[i]
            if trend and green and (wick - lv) * s < 0 and (c[i] - lv) * s > 0:
                yield "sweep", i, s, wick - s * 0.25 * atr[i]
            move = c[i - 1] / c[i - 25] - 1
            if move * -s > 0.15 and green and (c[i] - (h[i - 1] if s > 0 else l[i - 1])) * s > 0:
                yield "exhaustion", i, s, stop


def outcome(a, i, side, stop, rr):
    """enter at next open; stop checked first; exit at stop, target or after HOLD hours"""
    if i + 1 >= len(a):
        return None
    entry = a[i + 1, 1]
    sl = side * (entry - stop) / entry
    if not 0.008 <= sl <= 0.08:
        return None
    target = entry * (1 + side * sl * rr)
    bars = a[i + 1:i + 1 + HOLD]
    for t, o, h, l, c, _ in bars.tolist():
        if ((l if side > 0 else h) - stop) * side <= 0:
            px = o if (o - stop) * side < 0 else stop
            break
        if ((h if side > 0 else l) - target) * side >= 0:
            px = target
            break
    else:
        t, px = bars[-1, 0], bars[-1, 4]
    return dict(start=int(a[i + 1, 0]), end=int(t) + 3600, side=side, entry=float(entry), exit=float(px),
                sl=float(sl), gross=float(side * (px / entry - 1)))


def account(trades):
    """2% of equity at risk, max 3 open, leverage so liquidation is beyond the stop"""
    eq, open_, done, peak, dd = CAPITAL, [], [], CAPITAL, 0.0

    def close(upto):
        nonlocal eq, peak, dd
        for x in sorted([x for x in open_ if x["end"] <= upto], key=lambda x: x["end"]):
            open_.remove(x)
            x["pnl"] = x["size"] * (x["gross"] - COST)
            eq += x["pnl"]
            peak = max(peak, eq)
            dd = max(dd, 1 - eq / peak)
            done.append(x)

    for tr in sorted(trades, key=lambda x: (x["start"], -x["vol"])):
        close(tr["start"])
        if len(open_) >= MAXOPEN or any(x["pair"] == tr["pair"] for x in open_):
            continue
        x = dict(tr)
        x["lev"] = max(1, min(MAXLEV, int(1 / (x["sl"] + 0.0062))))
        free = eq - sum(y["margin"] for y in open_)
        x["size"] = min(eq * RISK / (x["sl"] + COST), free * x["lev"])
        if x["size"] <= 0:
            continue
        x["margin"] = x["size"] / x["lev"]
        open_.append(x)
    close(10 ** 12)
    return eq, done, dd


def report(trades):
    eq, done, dd = account(trades)
    if not done:
        return dict(n=0, final=eq)
    p = np.array([x["pnl"] for x in done])
    loss = -p[p < 0].sum()
    return dict(n=len(done), win=float((p > 0).mean() * 100), pf=float(p[p > 0].sum() / loss) if loss else 99.0,
                rr=float(p[p > 0].mean() / -p[p < 0].mean()) if (p > 0).any() and loss else 0.0,
                final=float(eq), dd=dd * 100, move=sum(x["gross"] for x in done) * 100,
                netmove=sum(x["gross"] - COST for x in done) * 100,
                lev=float(np.mean([x["lev"] for x in done])), levmin=min(x["lev"] for x in done),
                levmax=max(x["lev"] for x in done), margin=float(np.mean([x["margin"] for x in done])), done=done)


def main():
    pairs = get(API)
    assert pairs, "no instrument list"
    with ThreadPoolExecutor(8) as ex:
        data = dict(ex.map(load, pairs))
    liq = {}
    for p, a in data.items():
        if len(a) > 24 * 60:
            tr = a[(a[:, 0] >= TRAIN0) & (a[:, 0] < WEEK0)]
            if len(tr) > 24 * 60:
                liq[p] = float(np.median(tr[:, 4] * tr[:, 5]))
    coins = sorted(liq, key=liq.get, reverse=True)[:60]
    train, week = {}, {}
    for p in coins:
        a = data[p]
        for name, i, s, stop in signals(a):
            t = a[i, 0] + 3600
            if not TRAIN0 <= t < WEEK1:
                continue
            for rr in (2, 3):
                # training trades may only see candles before the week
                src = a[a[:, 0] < WEEK0] if t < WEEK0 else a
                if t < WEEK0 and i + 1 + HOLD > len(src):
                    continue
                r = outcome(src, i, s, stop, rr)
                if r:
                    r.update(pair=p, vol=float(a[i, 5] / max(a[i - 20:i, 5].mean(), 1e-12)))
                    (train if t < WEEK0 else week).setdefault(f"{name} 1:{rr}", []).append(r)
    mid = (TRAIN0 + WEEK0) // 2
    R = lambda xs: float(np.mean([(x["gross"] - COST) / (x["sl"] + COST) for x in xs])) if xs else -9.0
    rank = {k: (min(R([x for x in v if x["start"] < mid]), R([x for x in v if x["start"] >= mid])), R(v), len(v))
            for k, v in train.items() if len(v) >= 40}
    pick = max(rank, key=lambda k: rank[k][0])
    md = ["# One week simulation (14-20 Dec 2026), Rs10,000", "",
          f"Coins: {len(coins)} most liquid CoinDCX futures (by volume before 14 Dec). Cost {COST * 100:.3f}% round trip. Funding not counted.",
          f"**Chosen on training only: {pick}** (training avg R {rank[pick][1]:+.3f}, worse half {rank[pick][0]:+.3f}, signals {rank[pick][2]})", "",
          "| Setup | Train avg R | Train worse half | Week trades | Win % | RR | PF | Rs10,000 became | Max fall % |",
          "|---|---|---|---|---|---|---|---|---|"]
    for k in sorted(rank, key=lambda k: -rank[k][0]):
        s = report(week.get(k, []))
        row = f"| {k} | {rank[k][1]:+.3f} | {rank[k][0]:+.3f} | {s['n']} | "
        md.append(row + (f"{s['win']:.0f} | 1:{s['rr']:.2f} | {s['pf']:.2f} | {s['final']:,.0f} | {s['dd']:.1f} |" if s["n"] else "- | - | - | 10,000 | - |"))
    s = report(week.get(pick, []))
    if s["n"]:
        md += ["", "## Chosen setup, week detail",
               f"Price move gross {s['move']:+.1f}%, after costs {s['netmove']:+.1f}%. Leverage {s['levmin']}-{s['levmax']}x (avg {s['lev']:.1f}). Avg margin Rs {s['margin']:,.0f}.", "",
               "| Coin | Side | Entry time IST | Entry | Exit | Move % | Lev | Rs P&L |", "|---|---|---|---|---|---|---|---|"]
        for x in sorted(s["done"], key=lambda x: x["start"]):
            when = dt.datetime.fromtimestamp(x["start"], IST).strftime("%d %b %I:%M %p")
            md.append(f"| {x['pair'][2:-5]} | {'Long' if x['side'] > 0 else 'Short'} | {when} | {x['entry']:g} | {x['exit']:g} | {x['gross'] * 100:+.2f} | {x['lev']}x | {x['pnl']:+,.0f} |")
    open("results/week.md", "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
