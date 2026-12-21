"""Why the setups lost and how the stops were hit. Same data and rules as week.py."""
from week import *


def look(a, x, rr=3):
    i = int(np.searchsorted(a[:, 0], x["start"]))
    bars = a[i:i + HOLD]
    e, s, sl = x["entry"], x["side"], x["sl"]
    stop, target = e * (1 - s * sl), e * (1 + s * sl * rr)
    mfe = 0.0
    for n, (t, o, h, l, c, v) in enumerate(bars.tolist()):
        if ((l if s > 0 else h) - stop) * s <= 0:
            later = a[i + n:i + HOLD]
            back = ((later[:, 2].max() if s > 0 else later[:, 3].min()) - target) * s >= 0
            return "SL", n + 1, mfe, bool(back)
        best = s * ((h if s > 0 else l) / e - 1) / sl
        if (((h if s > 0 else l) - target) * s) >= 0:
            return "TP", n + 1, rr, False
        mfe = max(mfe, best)
    return "time", len(bars), mfe, False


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
    btc = data["B-BTC_USDT"]
    sets = {"train": [], "week": []}
    gross = {}
    for p in coins:
        a = data[p]
        for name, i, s, stop in signals(a):
            t = a[i, 0] + 3600
            if not TRAIN0 <= t < WEEK1:
                continue
            src = a[a[:, 0] < WEEK0] if t < WEEK0 else a
            if t < WEEK0 and i + 1 + HOLD > len(src):
                continue
            r = outcome(src, i, s, stop, 3)
            if not r:
                continue
            r.update(pair=p, vol=float(a[i, 5] / max(a[i - 20:i, 5].mean(), 1e-12)))
            if t < WEEK0:
                gross.setdefault(name, []).append((r["gross"] / r["sl"], COST / r["sl"]))
            if name == "sweep":
                j = int(np.searchsorted(btc[:, 0], a[i, 0]))
                r["withbtc"] = bool((btc[j, 4] - btc[j - 24, 4]) * s > 0)
                sets["train" if t < WEEK0 else "week"].append(r)
    md = ["# Why: stops and costs", "", "## Before costs vs costs (training, TP 3R, per trade, in units of risk)",
          "| Setup | Signals | Gross | Cost | Net |", "|---|---|---|---|---|"]
    for k, v in gross.items():
        g, c = np.mean(v, axis=0)
        md.append(f"| {k} | {len(v)} | {g:+.3f} | {c:.3f} | {g - c:+.3f} |")
    sets["week"] = account(sets["week"])[1]
    for label, ts_ in sets.items():
        rows = [(x, *look(data[x["pair"]][data[x["pair"]][:, 0] < (WEEK0 if label == "train" else WEEK1)], x)) for x in ts_]
        sls = [r for r in rows if r[1] == "SL"]
        n, m = len(rows), len(sls)
        pc = lambda f, base: f"{100 * sum(map(f, base)) / max(len(base), 1):.0f}% ({sum(map(f, base))})"
        md += ["", f"## Sweep 1:3, {label}: {n} trades",
               f"- SL {m}, TP {sum(r[1] == 'TP' for r in rows)}, time exit {sum(r[1] == 'time' for r in rows)}",
               f"- SL within 1h: {pc(lambda r: r[2] <= 1, sls)}; 2-4h: {pc(lambda r: 1 < r[2] <= 4, sls)}; 5-12h: {pc(lambda r: 4 < r[2] <= 12, sls)}; later: {pc(lambda r: r[2] > 12, sls)}",
               f"- Best profit before SL: under 0.5R {pc(lambda r: r[3] < .5, sls)}; 0.5-1R {pc(lambda r: .5 <= r[3] < 1, sls)}; 1-2R {pc(lambda r: 1 <= r[3] < 2, sls)}; 2R+ {pc(lambda r: r[3] >= 2, sls)}",
               f"- After SL, price still reached the 3R target within 48h: {pc(lambda r: r[4], sls)}",
               f"- Median SL distance {100 * np.median([x['sl'] for x in ts_]):.2f}%"]
        for tag, f in (("Long", lambda x: x["side"] > 0), ("Short", lambda x: x["side"] < 0),
                       ("With BTC 24h move", lambda x: x["withbtc"]), ("Against BTC 24h move", lambda x: not x["withbtc"])):
            g = [r for r in rows if f(r[0])]
            avg = np.mean([(r[0]["gross"] - COST) / (r[0]["sl"] + COST) for r in g]) if g else 0
            md.append(f"- {tag}: {len(g)} trades, SL {pc(lambda r: r[1] == 'SL', g)}, avg net {avg:+.3f}R")
    open("results/why.md", "w").write("\n".join(md) + "\n")
    print("\n".join(md))


run()
