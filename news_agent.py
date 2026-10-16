import google.generativeai as genai
import requests
import json

def run(symbol, api_key):
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-1.5-flash')

    # Free news API
    news_url = (
        f"https://cryptonews-api.com"
        f"/api/v1/category"
        f"?section=general"
        f"&items=5"
        f"&token=free"
    )

    try:
        news_response = requests.get(news_url)
        news_data = news_response.json()
        headlines = [
            item['title']
            for item in
            news_data.get('data', [])[:5]
        ]
    except:
        headlines = ["No news available"]

    prompt = f"""
    Latest Crypto News Headlines:
    {headlines}

    For {symbol}, analyze:
    1. Market sentiment
    2. Any direct impact
    3. Signal: BULLISH/BEARISH/NEUTRAL
    Give short JSON response only.
    """

    result = model.generate_content(prompt)

    try:
        return json.loads(result.text)
    except:
        return {"raw": result.text}
      
