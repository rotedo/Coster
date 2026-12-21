"""A: one-sided pressure + ATR stop. B: 4h/1D short squeeze (price up, OI down), 5m breakout entry.
CoinDCX 5m candles; open interest from Binance daily metrics (proxy)."""
import csv, io, json, time, zipfile, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import numpy as np

NOW = int(time.time()) // 300 * 300
DAY = 86400
T0, TMID = NOW - 60 * DAY, NOW - 30 * DAY
DAYS = 80
FEE, SLIP, FUND = 0.00118, 0.0010, 0.0002      # fee+GST round trip, slippage per trade, funding per 8h (assumed, always charged)
API = "https://api.coindcx.com/exchange/v1/derivatives/futures/data/active_instruments?margin_currency_short_name[]=USDT"
PUB = "https://public.coindcx.com/market_data/candlesticks"
OI = "https://data.binance.vision/data/futures/um/daily/metrics/{s}/{s}-metrics-{d}.zip"
SKIP = set("""BTC ETH XAU XAG PAXG XAUT BZ CL NATGAS COPPER XPT XPD TSLA NVDA AAPL MSTR COIN HOOD CRCL PLTR AMZN GOOGL META MSFT
INTC MU SNDK SPY QQQ DOGE SHIB 1000SHIB PEPE 1000PEPE BONK 1000BONK WIF FLOKI 1000FLOKI TRUMP PENGU USDC""".split())


def raw(url):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            time.sleep(2 * (k + 1))
        except Exception:
            time.sleep(2 * (k + 1))
    return None


def candles(pair):
    out, a = {}, NOW - DAYS * DAY
    while a < NOW:
        b = min(NOW, a + 800 * 300)
        x = raw(f"{PUB}?pair={pair}&from={a}&to={b}&resolution=5&pcode=f")
        d = json.loads(x) if x else []
        for k in (d.get("data", []) if isinstance(d, dict) else d):
            t = int(k["time"]); t = t // 1000 if t > 1e11 else t
            if t + 300 <= NOW:
                out[t] = (t, float(k["open"]), float(k["high"]), float(k["low"]), float(k["close"]), float(k["volume"]))
        a = b
    return np.array([out[t] for t in sorted(out)])


def oi_of(sym):
    def one(i):
        d = dt.datetime.fromtimestamp(NOW - i * DAY, dt.timezone.utc).strftime("%Y-%m-%d")
        b = raw(OI.format(s=sym + "USDT", d=d))
        if not b:
            return []
        z = zipfile.ZipFile(io.BytesIO(b))
        rows = []
        for x in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]))):
            try:
                t = dt.datetime.fromisoformat(x["create_time"][:19]).replace(tzinfo=dt.timezone.utc).timestamp()
                rows.append((t, float(x["sum_open_interest"])))
            except Exception:
                pass
        return rows
    with ThreadPoolExecutor(6) as ex:
        rows = sorted(r for part in ex.map(one, range(1, DAYS)) for r in part)
    return np.array(rows) if len(rows) > 5000 else None


def resample(a, s):
    key = (a[:, 0] // s).astype(np.int64)
    st = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    en = np.r_[st[1:], len(a)] - 1
    r = np.column_stack([key[st] * s, a[st, 1], np.maximum.reduceat(a[:, 2], st), np.minimum.reduceat(a[:, 3], st),
                         a[en, 4], np.add.reduceat(a[:, 5], st)])
    return r[r[:, 0] + s <= NOW]


def atr(a, n=14):
    pc = np.r_[a[0, 4], a[:-1, 4]]
    tr = np.maximum.reduce([a[:, 2] - a[:, 3], abs(a[:, 2] - pc), abs(a[:, 3] - pc)])
    out = tr.copy()
    for i in range(1, len(a)):
        out[i] = out[i - 1] + (tr[i] - out[i - 1]) / n
    return out


def supertrend(a, n=10, m=3.0):
    at, mid = atr(a, n), (a[:, 2] + a[:, 3]) / 2
    d, up, dn, c = np.ones(len(a)), mid - m * at, mid + m * at, a[:, 4]
    for i in range(1, len(a)):
        if c[i - 1] > up[i - 1]:
            up[i] = max(up[i], up[i - 1])
        if c[i - 1] < dn[i - 1]:
            dn[i] = min(dn[i], dn[i - 1])
        d[i] = 1 if c[i] > dn[i - 1] else -1 if c[i] < up[i - 1] else d[i - 1]
    return d


def oi_at(oi, when):
    j = np.searchsorted(oi[:, 0], when, side="right") - 1
    return oi[j, 1] if j >= 0 and when - oi[j, 0] < 3 * 3600 and oi[j, 1] > 0 else None


def run_trade(a5, i, side, stop, exit_rule, trend):
    """enter at open of 5m bar i. exit_rule: '4R' or key of a supertrend array (exit on flip)"""
    if i >= len(a5):
        return None
    e = a5[i, 1]
    risk = side * (e - stop) / e
    if not 0.002 <= risk <= 0.10:
        return None
    tp = e * (1 + side * 4 * risk)
    end = min(len(a5), i + 7 * 288)
    px, k = a5[end - 1, 4], end - 1
    st = None if exit_rule == "4R" else trend[exit_rule]
    for j in range(i, end):
        t, o, h, l, c, _ = a5[j]
        if ((l if side > 0 else h) - stop) * side <= 0:
            px, k = (o if (o - stop) * side < 0 else stop), j
            break
        if exit_rule == "4R":
            if ((h if side > 0 else l) - tp) * side >= 0:
                px, k = tp, j
                break
        elif j > i and st[j] == -side and st[j - 1] == side:
            px, k = c, j
            break
    held = (a5[k, 0] - a5[i, 0]) / 3600
    gross = side * (px / e - 1)
    return dict(tin=float(a5[i, 0]), tout=float(a5[k, 0] + 300), risk=float(risk), gross=float(gross),
                net=float(gross - FEE - SLIP - FUND * held / 8))


def work(pair):
    a5 = candles(pair)
    if len(a5) < 15000:
        return []
    oi = oi_of(pair[2:-5])
    if oi is None:
        return []
    t5 = a5[:, 0]
    a15, a1h, a4h, a1d = (resample(a5, s) for s in (900, 3600, 4 * 3600, DAY))
    flip5 = supertrend(a5)
    h_dir = supertrend(a1h)
    j = np.searchsorted(a1h[:, 0] + 3600, t5 + 300, side="right") - 1     # only closed 1h candles
    trend = {"ST5m": flip5, "ST1h": h_dir[np.clip(j, 0, None)]}
    at15, at5 = atr(a15), atr(a5)
    out = []

    def add(name, i, side, stop, rule, free):
        key = (name, rule)
        if a5[i, 0] < free.get(key, 0):
            return
        r = run_trade(a5, i, side, stop, rule, trend)
        if r:
            free[key] = r["tout"]
            out.append(dict(r, name=f"{name} | {rule}", sym=pair[2:-5]))

    free = {}
    at1 = atr(a1h)
    for k in range(25, len(a1h)):
        end = a1h[k, 0] + 3600
        if end < T0:
            continue
        w = a1h[k - 4:k + 1]
        move = w[-1, 4] - w[0, 1]
        side = 1 if move > 0 else -1
        if abs(move) < 2.5 * at1[k] or ((w[:, 4] - w[:, 1]) * side > 0).sum() < 4:
            continue
        if w[:, 5].mean() < 1.5 * a1h[k - 24:k - 4, 5].mean():
            continue
        now_, was = oi_at(oi, end), oi_at(oi, end - 5 * 3600)
        if now_ is None or was is None or now_ / was < 1.03:
            continue
        i = int(np.searchsorted(t5, end))
        q = int(np.searchsorted(a15[:, 0] + 900, end, side="right")) - 1
        if i >= len(a5):
            continue
        for mult in (1.0, 1.5):
            stop = a5[i, 1] - side * mult * at15[q]
            for rule in ("4R", "ST5m", "ST1h"):
                add(f"A pressure, SL {mult}ATR", i, side, stop, rule, free)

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
            candle = a5[i, 3] - 0.1 * at5[i]
            wide = min(candle, a5[i + 1, 1] - 1.5 * at15[int(np.searchsorted(a15[:, 0] + 900, a5[i, 0] + 300, side="right")) - 1])
            for sl_name, stop in (("SL candle low", candle), ("SL 1.5ATR 15m", wide)):
                for rule in ("4R", "ST5m", "ST1h"):
                    add(f"B squeeze {label}, {sl_name}", i + 1, 1, stop, rule, free)
    return out


def account(tr):
    """Rs1000, one trade at a time, whole balance, 5x"""
    bal, free, peak, dd, taken = 1000.0, 0, 1000.0, 0.0, []
    for x in sorted(tr, key=lambda x: x["tin"]):
        if x["tin"] < free or bal < 50:
            continue
        bal += max(5 * bal * x["net"], -bal)
        free = x["tout"]
        peak = max(peak, bal)
        dd = max(dd, 1 - bal / peak)
        taken.append(x)
    return bal, taken, dd * 100


def stats(tr):
    if not tr:
        return "0 | - | - | - | -"
    bal, taken, dd = account(tr)
    n = np.array([x["net"] for x in tr])
    w, l = n[n > 0], -n[n <= 0]
    rr = w.mean() / l.mean() if len(w) and len(l) else 0
    return f"{len(tr)} | {100 * len(w) / len(n):.0f}% | 1:{rr:.2f} | Rs{bal:,.0f} ({len(taken)}) | {dd:.0f}%"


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
    rows, used = [], 0
    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(work, coins):
            used += bool(r)
            rows += r
    md = ["# Pressure + ATR, and short squeeze + 5m breakout", "",
          f"Coins with signals: {used} of {len(coins)}. Cost: fee+GST {FEE * 100:.3f}% + slippage {SLIP * 100:.2f}% + funding {FUND * 100:.2f}% per 8h.",
          "Rs1000, one trade at a time, 5x, whole balance. P1 = older 30 days, P2 = last 30 days. TP is 4R; ST = exit on Supertrend flip.", "",
          "| Setup | Exit | P1 signals | P1 win | P1 RR | P1 Rs1000 (trades) | P1 max fall | P2 signals | P2 win | P2 RR | P2 Rs1000 (trades) | P2 max fall |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name in sorted({x["name"] for x in rows}):
        g = [x for x in rows if x["name"] == name]
        md.append(f"| {name} | {stats([x for x in g if x['tin'] < TMID])} | {stats([x for x in g if x['tin'] >= TMID])} |")
    open("results/sqz.md", "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
