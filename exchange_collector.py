import requests
import json
from datetime import datetime

def fetch_binance(symbol):
    url = (
        f"https://api.binance.com"
        f"/api/v3/depth"
        f"?symbol={symbol}USDT"
        f"&limit=20"
    )
    r = requests.get(url, timeout=10)
    data = r.json()
    return {
        "exchange": "binance",
        "symbol": symbol,
        "bids": data['bids'][:10],
        "asks": data['asks'][:10],
        "timestamp": datetime.utcnow()
                     .isoformat()
    }

def fetch_bybit(symbol):
    url = (
        f"https://api.bybit.com"
        f"/v5/market/orderbook"
        f"?category=spot"
        f"&symbol={symbol}USDT"
        f"&limit=20"
    )
    r = requests.get(url, timeout=10)
    data = r.json()
    book = data['result']
    return {
        "exchange": "bybit",
        "symbol": symbol,
        "bids": book['b'][:10],
        "asks": book['a'][:10],
        "timestamp": datetime.utcnow()
                     .isoformat()
    }

def fetch_delta(symbol):
    url = (
        f"https://api.delta.exchange"
        f"/v2/l2orderbook"
        f"/{symbol}USDT"
    )
    r = requests.get(url, timeout=10)
    data = r.json()
    book = data['result']
    return {
        "exchange": "delta",
        "symbol": symbol,
        "bids": book['buy'][:10],
        "asks": book['sell'][:10],
        "timestamp": datetime.utcnow()
                     .isoformat()
    }

def fetch_coindcx(symbol):
    url = (
        f"https://public.coindcx.com"
        f"/market_data/orderbook"
        f"?pair={symbol}USDT"
    )
    r = requests.get(url, timeout=10)
    data = r.json()
    return {
        "exchange": "coindcx",
        "symbol": symbol,
        "bids": data['bids'][:10],
        "asks": data['asks'][:10],
        "timestamp": datetime.utcnow()
                     .isoformat()
    }

def fetch_coinbase(symbol):
    url = (
        f"https://api.coinbase.com"
        f"/v2/prices"
        f"/{symbol}-USD/spot"
    )
    r = requests.get(url, timeout=10)
    data = r.json()
    return {
        "exchange": "coinbase",
        "symbol": symbol,
        "price": data['data']['amount'],
        "timestamp": datetime.utcnow()
                     .isoformat()
    }

def collect_all(symbol):
    results = {}
    fetchers = {
        "binance" : fetch_binance,
        "bybit"   : fetch_bybit,
        "delta"   : fetch_delta,
        "coindcx" : fetch_coindcx,
        "coinbase": fetch_coinbase,
    }
    for name, fn in fetchers.items():
        try:
            results[name] = fn(symbol)
        except Exception as e:
            results[name] = {
                "error": str(e)
            }
    return results
  
