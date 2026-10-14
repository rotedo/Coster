import boto3
import json
import requests

# Secrets Manager se tokens
client = boto3.client(
    'secretsmanager',
    region_name='ap-southeast-2'
)

# GitHub Token
gh_secret = client.get_secret_value(
    SecretId='coaster/github-token'
)
gh_keys = json.loads(
    gh_secret['SecretString']
)
GITHUB_TOKEN = gh_keys['GITHUB_TOKEN']

# Gemini + Telegram keys
secret = client.get_secret_value(
    SecretId='Gemini-keys'
)
keys = json.loads(secret['SecretString'])
BACKTESTER_KEY = keys['BACKTESTER_KEY']
TELEGRAM_TOKEN = keys['TELEGRAM_TOKEN']
TELEGRAM_CHAT_ID = keys['TELEGRAM_CHAT_ID']

# GitHub Config
REPO  = "tumhara-username/coaster"
FILE  = "backtester_template.py"
BRANCH = "main"

# GitHub se file read karo
url = (
    f"https://api.github.com"
    f"/repos/{REPO}/contents/{FILE}"
)
headers = {
    "Authorization": f"token {GITHUB_TOKEN}"
}
response = requests.get(url, headers=headers)
content  = response.json()

import base64
code = base64.b64decode(
    content['content']
).decode('utf-8')

# Gemini se strategy fill karwao
# (yahan Gemini API call hogi)

# Result Telegram par bhejo
telegram_url = (
    f"https://api.telegram.org"
    f"/bot{TELEGRAM_TOKEN}"
    f"/sendMessage"
)
requests.post(telegram_url, json={
    "chat_id": TELEGRAM_CHAT_ID,
    "text"   : "Backtest complete!"
})
