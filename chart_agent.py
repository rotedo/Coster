import google.generativeai as genai
import requests
import json

def run(symbol, timeframe, api_key):
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-1.5-flash')

    # Binance se candle data
    url = (
        f"https://api.binance.com"
        f"/api/v3/klines"
        f"?symbol={symbol}USDT"
        f"&interval={timeframe}"
        f"&limit=50"
    )
    response = requests.get(url)
    candles  = response.json()

    # Last 10 candles ka summary
    recent = candles[-10:]
    closes = [c[4] for c in recent]

    prompt = f"""
    Chart Data for {symbol} ({timeframe}):
    Last 10 closes: {closes}

    Analyze:
    1. Trend direction
    2. Key levels
    3. Pattern detected
    4. Signal: BUY/SELL/HOLD
    Give short JSON response only.
    """

    result = model.generate_content(prompt)

    try:
        return json.loads(result.text)
    except:
        return {"raw": result.text}
