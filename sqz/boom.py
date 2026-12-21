"""When did CYS, SKYAI, EGLD, EDEN explode, what came before, and when would a detector fire?
Then the same detectors on 150 coins to count false alarms."""
from sqz import *

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
when = lambda t: dt.datetime.fromtimestamp(t, IST).strftime("%d %b %I:%M %p")
FOUR = ["CYS", "SKYAI", "EGLD", "EDEN"]
DEC1 = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc).timestamp()


def detect(a5):
    """name -> indices of the 5m candle at whose CLOSE the alert fires (24h cool-down)"""
    t, o, h, l, c, v = a5.T
    n = len(a5)
    cv = np.r_[0, np.cumsum(v)]
    out = {"A 5m": [], "B 30m": [], "C 1h": []}
    last = {k: 0 for k in out}
    for i in range(72 * 12 + 24, n):
        hi = h[i - 288:i].max()
        if c[i] <= hi * 0.995:
            continue
        base = (cv[i - 12] - cv[i - 300]) / 288
        if base <= 0:
            continue
        ok = {"A 5m": c[i] > hi and v[i] >= 5 * base,
              "B 30m": c[i] > h[i - 293:i - 5].max() and c[i] / o[i - 5] >= 1.04 and (cv[i + 1] - cv[i - 5]) / 6 >= 4 * base,
              "C 1h": int(t[i] + 300) % 3600 == 1800 % 3600 and c[i] > h[i - 299:i - 11].max() and c[i] / o[i - 11] >= 1.05
              and (cv[i + 1] - cv[i - 11]) / 12 >= 3 * base}
        for k, good in ok.items():
            if good and t[i] >= last[k]:
                last[k] = t[i] + DAY
                out[k].append(i)
    return out


def tight(a5, i):
    """previous 72h (without the last 2h) stayed inside a 20% range"""
    a = a5[max(0, i - 72 * 12 - 24):i - 24]
    return a[:, 2].max() / a[:, 3].min() <= 1.20


def follow(a5, i):
    """entry next open; SL = low of the last 2h (max 8%)"""
    if i + 2 >= len(a5):
        return None
    e = a5[i + 1, 1]
    stop = max(a5[i - 23:i + 1, 3].min(), e * 0.92)
    risk = (e - stop) / e
    if risk < 0.005:
        return None
    res = dict(e=e, stop=stop, risk=risk, tin=a5[i + 1, 0])
    for n in (3, 5):
        end = min(len(a5), i + 1 + 72 * 12)
        px, k = a5[end - 1, 4], end - 1
        for q in range(i + 1, end):
            if a5[q, 3] <= stop:
                px, k = min(stop, a5[q, 1]), q
                break
            if a5[q, 2] >= e * (1 + n * risk):
                px, k = e * (1 + n * risk), q
                break
        res[n] = dict(tin=a5[i + 1, 0], tout=a5[k, 0] + 300,
                      net=float(px / e - 1 - FEE - SLIP - FUND * (a5[k, 0] - a5[i + 1, 0]) / 3600 / 8))
    w = a5[i + 1:i + 1 + 72 * 12]
    low = np.flatnonzero(w[:, 3] <= stop)
    res["best"] = float(w[:low[0] if len(low) else len(w), 2].max(initial=e) / e - 1)
    return res


def story(sym, a5, oi, btc):
    day = resample(a5, DAY)
    boom = next((k for k in range(1, len(day)) if day[k, 0] >= DEC1 and day[k, 2] >= 1.15 * day[k - 1, 4]), None)
    if boom is None:
        return [f"## {sym}: no 15% day found in December"]
    start = day[boom, 0]
    i0, i1 = np.searchsorted(a5[:, 0], [start - DAY, start + 2 * DAY])
    md = [f"## {sym}: first 15% day starts {when(start)}", "", "| Alert | Fired at (IST) | Price | Already up from 24h low | SL % | Best rise before SL (72h) | 1:3 result |", "|---|---|---|---|---|---|---|"]
    first = None
    for name, idx in detect(a5).items():
        hit = [i for i in idx if i0 <= i < i1]
        if not hit:
            md.append(f"| {name} | no alert | - | - | - | - | - |")
            continue
        i = hit[0]
        first = i if first is None else min(first, i)
        r = follow(a5, i)
        md.append(f"| {name} | {when(a5[i, 0] + 300)} | {a5[i, 4]:.6g} | {100 * (a5[i, 4] / a5[i - 288:i, 3].min() - 1):.1f}% | "
                  + (f"{100 * r['risk']:.1f} | {100 * r['best']:.0f}% | {100 * r[3]['net']:+.1f}% |" if r else "- | - | - |"))
    if first is None:
        return md
    i, T = first, a5[first, 0] + 300
    def rng(hours, gap=2):
        a = a5[max(0, i - (hours + gap) * 12):i - gap * 12]
        return 100 * (a[:, 2].max() / a[:, 3].min() - 1)
    def chg(x, y):
        return "n/a" if x is None or y is None else f"{100 * (y / x - 1):+.1f}%"
    at = lambda s: None if oi is None else oi_at(oi, s)
    vol = lambda a, b: a5[a:b, 5].mean()
    bj = np.searchsorted(btc[:, 0], a5[i, 0])
    md += ["", f"Before first alert: 7d change {100 * (a5[i - 24, 4] / a5[max(0, i - 2016), 4] - 1):+.0f}%, 72h range {rng(72):.0f}%, 24h range {rng(24):.0f}%.",
           f"OI: 24h before {chg(at(T - DAY - 3600), at(T - 3600))}, last 1h {chg(at(T - 3600), at(T))}, next 1h {chg(at(T), at(T + 3600))}, next 4h {chg(at(T), at(T + 4 * 3600))}.",
           f"Volume: alert hour vs previous 24h average {vol(i - 11, i + 1) / max(vol(i - 300, i - 12), 1e-12):.1f}x. BTC in last 4h {100 * (btc[bj, 4] / btc[bj - 48, 4] - 1):+.1f}%.",
           "", "| 30 min block | Price change | Volume vs normal | OI change |", "|---|---|---|---|"]
    base = vol(i - 300, i - 12)
    for s in range(i - 17, i + 19, 6):
        if s + 6 <= len(a5):
            md.append(f"| {when(a5[s, 0])} | {100 * (a5[s + 5, 4] / a5[s, 1] - 1):+.1f}% | {vol(s, s + 6) / max(base, 1e-12):.1f}x | {chg(at(a5[s, 0]), at(a5[s + 5, 0] + 300))} |")
    return md


def main():
    pairs = json.loads(raw(API))
    name = lambda p: p.split("-", 1)[1].rsplit("_", 1)[0]

    def volume(p):
        x = raw(f"{PUB}?pair={p}&from={TMID - 30 * DAY}&to={TMID}&resolution=1D&pcode=f")
        d = json.loads(x) if x else []
        d = d.get("data", []) if isinstance(d, dict) else d
        return p, float(np.median([float(k["volume"]) * float(k["close"]) for k in d])) if len(d) > 20 else 0

    with ThreadPoolExecutor(8) as ex:
        vol = dict(ex.map(volume, [p for p in pairs if name(p) not in SKIP]))
    coins = [p for p in sorted(vol, key=vol.get, reverse=True) if vol[p] >= 1_000_000][:150]
    coins += [f"B-{s}_USDT" for s in FOUR if f"B-{s}_USDT" not in coins]
    with ThreadPoolExecutor(8) as ex:
        data = {name(p): a for p, a in zip(coins, ex.map(candles, coins)) if len(a) > 3000}
    btc = candles("B-BTC_USDT")
    md = ["# Explosions: timing and alerts", ""]
    for s in FOUR:
        md += story(s, data[s], oi_of(s), btc) + [""] if s in data else [f"## {s}: no data", ""]
    res = {}
    for s, a in data.items():
        for k, idx in detect(a).items():
            for i in idx:
                if a[i, 0] < T0 or i + 72 * 12 >= len(a):      # only alerts with a full 72h after them
                    continue
                r = follow(a, i)
                if r:
                    res.setdefault(k, []).append(r)
                    if tight(a, i):
                        res.setdefault(k + " + tight range", []).append(r)
    md += ["## Same alerts on all coins, 60 days (Rs1000, 5x, one at a time)", "",
           "| Alert | Total alerts | +20% before SL | 1:3 win | 1:3 Rs1000 | 1:3 trades | 1:5 win | 1:5 Rs1000 | P1 1:3 Rs1000 | P2 1:3 Rs1000 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for k in sorted(res):
        g = res[k]
        cells = []
        for n in (3, 5):
            tr = [r[n] for r in g]
            bal, taken, _ = account(tr)
            cells.append((100 * np.mean([x["net"] > 0 for x in tr]), bal, len(taken)))
        p1, p2 = (account([r[3] for r in g if (r["tin"] < TMID) == old])[0] for old in (True, False))
        md.append(f"| {k} | {len(g)} | {100 * np.mean([r['best'] >= 0.20 for r in g]):.0f}% | {cells[0][0]:.0f}% | Rs{cells[0][1]:,.0f} | {cells[0][2]} | {cells[1][0]:.0f}% | Rs{cells[1][1]:,.0f} | Rs{p1:,.0f} | Rs{p2:,.0f} |")
    open("results/boom.md", "w").write("\n".join(md) + "\n")
    print("\n".join(md))


main()
