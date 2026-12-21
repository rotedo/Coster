"""Find 1h FVGs (BTC, ETH, XAU) from the last 10 days that were filled and then reversed."""
import json, time, urllib.request, datetime as dt

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
when = lambda t: dt.datetime.fromtimestamp(t, IST).strftime("%d %b %I:%M %p")
NOW = int(time.time())
PUB = "https://public.coindcx.com/market_data/candlesticks"


def candles(sym):
    u = f"{PUB}?pair=B-{sym}_USDT&from={NOW - 14 * 86400}&to={NOW}&resolution=60&pcode=f"
    d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read())
    out = {}
    for k in d.get("data", []) if isinstance(d, dict) else d:
        t = int(k["time"]); t = t // 1000 if t > 1e11 else t
        if t + 3600 <= NOW:
            out[t] = [t, float(k["open"]), float(k["high"]), float(k["low"]), float(k["close"])]
    return [out[t] for t in sorted(out)]


found, data = [], {}
for sym in ("BTC", "ETH", "XAU"):
    a = data[sym] = candles(sym)
    for i in range(16, len(a)):
        if a[i][0] < NOW - 10 * 86400:
            continue
        atr = sum(x[2] - x[3] for x in a[i - 14:i]) / 14
        for side in (1, -1):
            lo, hi = (a[i - 2][2], a[i][3]) if side > 0 else (a[i][2], a[i - 2][3])
            if hi - lo < 0.3 * atr:
                continue
            far, near = (lo, hi) if side > 0 else (hi, lo)
            # first touch of the gap
            j = next((j for j in range(i + 1, len(a)) if ((a[j][3] if side > 0 else a[j][2]) - near) * side <= 0), None)
            if j is None:
                continue
            ext, fill, cisd, move, k_end, level = None, 0, None, 0, None, None
            for k in range(j, min(len(a), j + 30)):
                t, o, h, l, c = a[k]
                x = l if side > 0 else h
                if ext is None or (x - ext) * side < 0:
                    ext = x
                    # CISD level: open of the first candle of the run against us that made this extreme
                    q = k
                    while q > 0 and (a[q][4] - a[q][1]) * side >= 0 and q > k - 3:
                        q -= 1
                    while q > 0 and (a[q - 1][4] - a[q - 1][1]) * side < 0:
                        q -= 1
                    level = a[q][1] if (a[q][4] - a[q][1]) * side < 0 else None
                    cisd, move, k_end = None, 0, None
                elif level is not None and cisd is None and (c - level) * side > 0:
                    cisd = k
                if (c - far) * side < 0:          # closed through the gap: failed
                    break
                m = side * ((h if side > 0 else l) - ext)
                if k > j and m > move:
                    move, k_end = m, k
                fill = max(fill, min(1.0, side * (near - ext) / (hi - lo)))
            if k_end and move >= 2 * atr and fill >= 0.5:
                found.append(dict(sym=sym, side=side, i=i, j=j, lo=lo, hi=hi, fill=fill, cisd=cisd, level=level,
                                  ext=ext, k=k_end, move=move / atr, pct=100 * move / ext))

found.sort(key=lambda f: (f["cisd"] is None, -min(f["fill"], 1.0), -f["move"]))
for f in found[:8]:
    a = data[f["sym"]]
    ex = next(k for k in range(f["j"], len(a)) if (a[k][3] if f["side"] > 0 else a[k][2]) == f["ext"])
    print(f["sym"], "bull" if f["side"] > 0 else "bear", "gap", f["lo"], "-", f["hi"], "made", when(a[f["i"] - 1][0]),
          "| touch", when(a[f["j"]][0]), "| extreme", f["ext"], when(a[ex][0]), "fill %d%%" % (100 * f["fill"]),
          "| CISD", "%s close %s level %s" % (when(a[f["cisd"]][0]), a[f["cisd"]][4], f["level"]) if f["cisd"] is not None else "no",
          "| reversal %.2f%% (%.1f ATR) till" % (f["pct"], f["move"]), when(a[f["k"]][0]))
json.dump(dict(found=found[:8], data=data), open("results/fvg.json", "w"))
print("total", len(found))
