"""Data: Binance USDT-M 15m candles (data.binance.vision), only coins listed on CoinDCX futures."""
import io, json, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np

# Alt coins only. BTC, ETH, gold/silver/gas, stocks and meme coins are left out on purpose.
COINS = """SOL XRP BNB ADA AVAX LINK DOT SUI APT NEAR ATOM INJ SEI TIA ARB OP STRK ZK POL IMX
UNI AAVE CRV LDO PENDLE ENA ONDO DYDX GMX SNX COMP SKY JUP RAY PYTH JTO W RENDER TAO FET WLD ARKM
GRT FIL AR ICP HBAR ALGO VET XLM LTC BCH ETC TRX TON KAS STX RUNE EGLD FLOW SAND MANA AXS GALA
ENS CHZ ENJ ZEC DASH XMR KSM MINA ROSE CFX CKB ONE ZIL IOTA NEO QTUM THETA SUSHI YFI 1INCH ZRX
KAVA CELO ANKR SKL STORJ LPT BLUR ID EDU CYBER XAI ALT MANTA DYM PIXEL PORTAL ETHFI REZ SAGA TNSR
IO ZRO G LISTA EIGEN SCR MOVE ME USUAL VANA BIO HYPE BERA IP KAITO LAYER SHELL RED NIL PARTI INIT
SOPH HUMA SPK SAHARA ERA PROVE LINEA XPL ASTER AVNT MORPHO VIRTUAL AERO CAKE ORDI API3 BAND RSR
TRB UMA LRC RLC ILV MAGIC MASK SSV JASMY""".split()

MONTHS = ["2025-10", "2025-11", "2025-12"] + [f"2026-{m:02d}" for m in range(1, 12)]
BASE = "https://data.binance.vision/data/futures/um/monthly/klines"
DCX = ("https://api.coindcx.com/exchange/v1/derivatives/futures/data/active_instruments"
       "?margin_currency_short_name[]=USDT")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except Exception:
            pass
    return None


def coindcx_coins():
    raw = get(DCX)
    if not raw:
        return None
    return {p.split("-", 1)[1].rsplit("_", 1)[0] for p in json.loads(raw)}


def month(sym, m):
    raw = get(f"{BASE}/{sym}/15m/{sym}-15m-{m}.zip")
    if not raw:
        return []
    z = zipfile.ZipFile(io.BytesIO(raw))
    rows = []
    for line in z.read(z.namelist()[0]).decode().splitlines():
        p = line.split(",")
        if p[0].isdigit():
            rows.append((int(p[0]) // 1000, *map(float, p[1:6])))
    return rows


def load():
    listed = coindcx_coins()
    coins = [c for c in dict.fromkeys(COINS) if listed is None or c in listed]

    def one(c):
        rows = [r for m in MONTHS for r in month(c + "USDT", m)]
        return c, np.array(rows) if len(rows) > 3000 else None

    coins.append("BTC")   # market filter only, never traded
    with ThreadPoolExecutor(24) as ex:
        data = {c: a for c, a in ex.map(one, coins) if a is not None}
    return data, listed is not None
