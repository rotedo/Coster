import boto3,json,requests

def _keys():
    k=json.loads(boto3.client('secretsmanager',
        region_name='ap-southeast-2')
        .get_secret_value(SecretId='Gemini-keys')
        ['SecretString'])
    return k

def send_telegram(msg,token,chat):
    requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id":chat,"text":msg},timeout=5)

def run(symbol,ob_data,ch_data,nw_data,
        raw_data,api_key,tg_token,tg_chat):
    import google.generativeai as genai
    genai.configure(api_key=api_key)
    model=genai.GenerativeModel('gemini-1.5-flash')
    prompt=f"""You are Master Brain trading AI.
Symbol: {symbol}
Order Book Analysis: {json.dumps(ob_data)[:300]}
Chart Analysis: {json.dumps(ch_data)[:300]}
News Sentiment: {json.dumps(nw_data)[:200]}
Raw Exchange Data: {json.dumps(raw_data)[:300]}
Return ONLY valid JSON:
{{"signal":"BUY/SELL/HOLD/WAIT",
"entry":0.0,"sl":0.0,"target":0.0,
"reason":"string","wait_level":0.0}}"""
    res=model.generate_content(prompt)
    txt=res.text.strip()
    if "```" in txt:txt=txt.split("```")[1].replace("json","").strip()
    try:parsed=json.loads(txt)
    except:parsed={"signal":"HOLD","reason":"parse error"}
    sig=parsed.get('signal')
    if sig in ['BUY','SELL','WAIT']:
        msg=(f"🚨 {symbol}: {sig}\n"
             f"Entry: {parsed.get('entry')}\n"
             f"SL: {parsed.get('sl')}\n"
             f"Target: {parsed.get('target')}\n"
             f"Reason: {parsed.get('reason')}")
        send_telegram(msg,tg_token,tg_chat)
    return parsed
            
