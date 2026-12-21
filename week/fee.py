"""Same rules and data as week.py, with the owner's exact CoinDCX fees."""
import week as W
from week import *

# fee incl GST (round trip) + slippage 0.10% per trade (limit entry: only the exit slips, 0.05%)
CASES = {"Market entry + market exit": 0.00118 + 0.001, "Limit entry + market exit": 0.000826 + 0.0005}


def limit_outcome(a, i, side, stop, rr):
    """limit at the signal candle close; filled only if the next candle trades through it"""
    if i + 1 >= len(a):
        return None
    price = a[i, 4]
    nxt = a[i + 1]
    if ((nxt[3] if side > 0 else nxt[2]) - price) * side >= 0:
        return None
    b = a.copy()
    b[i + 1, 1] = price if (nxt[1] - price) * side > 0 else nxt[1]
    r = outcome(b, i, side, stop, rr)
    # target on the fill candle may have come before the fill: do not count it
    if r and r["end"] == int(nxt[0]) + 3600 and r["gross"] > 0:
        j = b[i + 1:].copy()
        j[0, 2 if side > 0 else 3] = b[i + 1, 1]
        b[i + 1:] = j
        r = outcome(b, i, side, stop, rr)
    return r


def run():
    pairs = get(API)
    with ThreadPoolExecutor(8) as ex:
        data = dict(ex.map(load, pairs))
    liq = {}
    for p, a in data.items():
        if len(a) > 24 * 60:
            tr = a[(a[:, 0] >= TRAIN0) & (a[:, 0] < WEEK0)]
            if len(tr) > 24 * 60:
                liq[p] = float(np.median(tr[:, 4] * tr[:, 5]))
    coins = sorted(liq, key=liq.get, reverse=True)[:60]
    sigs = [(p, list(signals(data[p]))) for p in coins]
    md = ["# Exact CoinDCX fees, Rs10,000, 14-20 Dec 2026"]
    mid = (TRAIN0 + WEEK0) // 2
    for label, cost in CASES.items():
        W.COST = cost
        fill = limit_outcome if label.startswith("Limit") else outcome
        train, week = {}, {}
        for p, found in sigs:
            a = data[p]
            past = a[a[:, 0] < WEEK0]
            for name, i, s, stop in found:
                t = a[i, 0] + 3600
                if not TRAIN0 <= t < WEEK1 or (t < WEEK0 and i + 1 + HOLD > len(past)):
                    continue
                for rr in (2, 3):
                    r = fill(past if t < WEEK0 else a, i, s, stop, rr)
                    if r:
                        r.update(pair=p, vol=float(a[i, 5] / max(a[i - 20:i, 5].mean(), 1e-12)))
                        (train if t < WEEK0 else week).setdefault(f"{name} 1:{rr}", []).append(r)
        R = lambda xs: float(np.mean([(x["gross"] - cost) / (x["sl"] + cost) for x in xs])) if xs else -9.0
        rank = {k: (min(R([x for x in v if x["start"] < mid]), R([x for x in v if x["start"] >= mid])), R(v))
                for k, v in train.items() if len(v) >= 40}
        pick = max(rank, key=lambda k: rank[k][0])
        md += ["", f"## {label} (cost {cost * 100:.4f}%)", f"Best on training: {pick}", "",
               "| Setup | Train avg R | Train worse half | Trades | Win % | RR | PF | Final | Fee+GST Rs |", "|---|---|---|---|---|---|---|---|---|"]
        rate = (0.00118 if label.startswith("Market") else 0.000826)
        for k in dict.fromkeys(["sweep 1:3", pick]):
            s = report(week.get(k, []))
            fee = sum(x["size"] for x in s["done"]) * rate
            md.append(f"| {k} | {rank[k][1]:+.3f} | {rank[k][0]:+.3f} | {s['n']} | {s['win']:.0f} | 1:{s['rr']:.2f} | {s['pf']:.2f} | {s['final']:,.0f} | {fee:,.0f} |")
    open("results/fee.md", "w").write("\n".join(md) + "\n")
    print("\n".join(md))


run()
