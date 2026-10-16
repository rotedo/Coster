import boto3
import json

client = boto3.client(
    'secretsmanager',
    region_name='ap-southeast-2'
)

# Gemini keys
secret = client.get_secret_value(
    SecretId='Gemini-keys'
)
keys = json.loads(secret['SecretString'])

order_book_key = keys['ORDER_BOOK_KEY']
chart_key = keys['CHART_KEY']
master_brain_key = keys['MASTER_BRAIN_KEY']
news_key = keys['NEWS_KEY']
backtester_key = keys['BACKTESTER_KEY']

# GitHub Token
gh_secret = client.get_secret_value(
    SecretId='coaster/github-token'
)
gh_keys = json.loads(gh_secret['SecretString'])
GITHUB_TOKEN = gh_keys['GITHUB_TOKEN']
