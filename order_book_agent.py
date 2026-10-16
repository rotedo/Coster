import google.generativeai as genai
import requests
import json

def run(symbol, api_key):
    # Gemini configure karo
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-1.5-flash')

    # Order book data fetch karo
    # (Binance free API)
    url = (
        f"https://api.binance.com"
        f"/api/v3/depth"
        f"?symbol={symbol}USDT"
        f"&limit=20"
    )
    response = requests.get(url)
    data = response.json()

    bids = data['bids'][:5]
    asks = data['asks'][:5]

    # Gemini se analysis lo
    prompt = f"""
    Order Book Data for {symbol}:
    Top Bids: {bids}
    Top Asks: {asks}

    Analyze:
    1. Buy/Sell pressure
    2. Support/Resistance levels
    3. Signal: BUY/SELL/HOLD
    Give short JSON response only.
    """

    result = model.generate_content(prompt)

    try:
        return json.loads(result.text)
    except:
        return {"raw": result.text}
      
