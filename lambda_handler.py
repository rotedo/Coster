# lambda_handler.py
import json
import data_merger

SYMBOLS = ['BTC', 'ETH', 'SOL']

def handler(event, context):
    results = {}
    for symbol in SYMBOLS:
        try:
            result = data_merger.run(
                symbol
            )
            results[symbol] = "success"
        except Exception as e:
            results[symbol] = str(e)
    return {
        'statusCode': 200,
        'body': json.dumps(results)
    }
  
