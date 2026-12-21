"""4h/1D short squeeze -> 5m breakout -> SL 1 / 1.5 ATR(14, 5m). Timing and sample trades."""
import random
from sqz import *

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
when = lambda t: dt.datetime.fromtimestamp(t, IST).strftime("%d %b %I:%M %p")


def work(pair):
    a5 = candles(pair)
    if len(a5) < 15000:
        return []
    oi = oi_of(pair[2:-5])
    if oi is None:
        return []
    t5 = a5[:, 0]
    a1h, a4h, a1d = (resample(a5, s) for s in (3600, 4 * 3600, DAY))
    j = np.searchsorted(a1h[:, 0] + 3600, t5 + 300, side="right") - 1
    trend = {"ST1h": supertrend(a1h)[np.clip(j, 0, None)]}
    at5, out = atr(a5), []
    for label, bars, span, wait in (("4h", a4h, 4 * 3600, DAY), ("1D", a1d, DAY, 3 * DAY)):
        at, busy = atr(bars), 0
        for k in range(14, len(bars)):
            end = bars[k, 0] + span
            if end < T0 - wait or end < busy:
                continue
            now_, was = oi_at(oi, end), oi_at(oi, end - 3 * span)
            if now_ is None or was is None or bars[k, 4] - bars[k - 3, 4] < 1.5 * at[k] or now_ / was > 0.98:
                continue
            level = bars[k - 2:k + 1, 2].max()
            i0, i1 = np.searchsorted(t5, [end, end + wait])
            hit = [i for i in range(i0, i1) if a5[i, 4] > level]
            if not hit:
                continue
            busy, i = end + wait, hit[0]
            if i + 1 >= len(a5) or a5[i, 0] < T0:
                continue
            e = a5[i + 1, 1]
            for mult in (1.0, 1.5):
                stop = e - mult * at5[i]
                risk = (e - stop) / e
                if not 0.002 <= risk <= 0.10:
                    continue
                # how far and how fast, before the stop
                reach, peak, peak_h = {}, 0.0, 0.0
                for q in range(i + 1, min(len(a5), i + 1 + 7 * 288)):
                    if a5[q, 3] <= stop:
                        break
                    r = (a5[q, 2] - e) / (e - stop)
                    h = (a5[q, 0] + 300 - a5[i + 1, 0]) / 3600
                    if r > peak:
                        peak, peak_h = r, h
                    for n in (1, 2, 4, 10):
                        if r >= n:
                            reach.setdefault(n, h)
                for rule in ("4R", "ST1h"):
                    x = run_trade(a5, i + 1, 1, stop, rule, trend)
                    if x:
                        x.update(name=f"{label} | {mult} ATR | {rule}", key=f"{label} | {mult} ATR", rule=rule,
                                 sym=pair[2:-5], sq=float(end), wait=float((a5[i + 1, 0] - end) / 3600),
                                 entry=float(e), stop=float(stop), exit=float(e * (1 + x["gross"])),
                                 reach=reach, peak=float(peak), peak_h=float(peak_h))
                        out.append(x)
    return out


def rr(v):
    return f"1:{max(1, round(v))}" if v >= 0.5 else "1:0"


def main():
    pairs = [p for p in json.loads(raw(API)) if p.split("-", 1)[1].rsplit("_", 1)[0] not in SKIP]

    def volume(p):
        x = raw(f"{PUB}?pair={p}&from={TMID - 30 * DAY}&to={TMID}&resolution=1D&pcode=f")
        d = json.loads(x) if x else []
        d = d.get("data", []) if isinstance(d, dict) else d
        return p, float(np.median([float(k["volume"]) * float(k["close"]) for k in d])) if len(d) > 20 else 0

    with ThreadPoolExecutor(8) as ex:
        vol = dict(ex.map(volume, pairs))
    coins = [p for p in sorted(vol, key=vol.get, reverse=True) if vol[p] >= 1_000_000][:150]
    with ThreadPoolExecutor(4) as ex:
        rows = [r for part in ex.map(work, coins) for r in part]
    md = ["# Squeeze + 5m breakout, ATR(5m) stop", "", "## Results (60 days, Rs1000, 5x, one at a time)",
          "| Setup | Total signals | Trades taken | Win | RR | Final | Median SL % |", "|---|---|---|---|---|---|---|"]
    for name in sorted({r["name"] for r in rows}):
        g = [r for r in rows if r["name"] == name]
        bal, taken, dd = account(g)
        n = np.array([r["net"] for r in g])
        w, l = n[n > 0], -n[n <= 0]
        md.append(f"| {name} | {len(g)} | {len(taken)} | {100 * len(w) / len(n):.0f}% | {rr(w.mean() / l.mean() if len(w) and len(l) else 0)} | Rs{bal:,.0f} | {100 * np.median([r['risk'] for r in g]):.2f} |")
    md += ["", "## Timing (entry to level, before SL)",
           "| Setup | Squeeze to entry median h | Reached 1:1 | 1:2 | 1:4 | 1:10 | Median h to 1:2 | Median h to 1:4 |", "|---|---|---|---|---|---|---|---|"]
    for key in sorted({r["key"] for r in rows}):
        g = [r for r in rows if r["key"] == key and r["rule"] == "4R"]
        share = lambda n: f"{100 * sum(n in r['reach'] for r in g) / len(g):.0f}%"
        med = lambda n: f"{np.median([r['reach'][n] for r in g if n in r['reach']]):.1f}" if any(n in r["reach"] for r in g) else "-"
        md.append(f"| {key} | {np.median([r['wait'] for r in g]):.1f} | {share(1)} | {share(2)} | {share(4)} | {share(10)} | {med(2)} | {med(4)} |")
    random.seed(21)
    for pick in ("4h | 1.5 ATR | 4R", "1D | 1.5 ATR | 4R"):
        taken = account([r for r in rows if r["name"] == pick])[1]
        sample = sorted(random.sample(taken, min(len(taken), 7 if pick.startswith("4h") else 3)), key=lambda r: r["tin"])
        md += ["", f"## Random trades: {pick}", "| Coin | Squeeze close IST | Entry time IST | Entry | SL | Exit | Result | Hold h | Peak RR before SL |", "|---|---|---|---|---|---|---|---|---|"]
        for r in sample:
            md.append(f"| {r['sym']} | {when(r['sq'])} | {when(r['tin'])} | {r['entry']:.6g} | {r['stop']:.6g} | {r['exit']:.6g} | {'Profit' if r['net'] > 0 else 'Loss'} {100 * r['net']:+.2f}% | {(r['tout'] - r['tin']) / 3600:.1f} | {rr(r['peak'])} |")
    open("results/atr.md", "w").write("\n".join(md) + "\n")
    print("\n".join(md))


main()
