import json
import boto3
from datetime import datetime

s3     = boto3.client('s3')
BUCKET = 'coaster-data'

def merge_and_save(symbol, data):
    merged = {
        "symbol"   : symbol,
        "timestamp": datetime.utcnow()
                     .isoformat(),
        "exchanges": data,
        "summary"  : {
            "total_sources": len(
                data.keys()
            ),
            "success": len([
                k for k, v
                in data.items()
                if 'error'
                not in v
            ]),
            "failed": len([
                k for k, v
                in data.items()
                if 'error' in v
            ])
        }
    }

    key = (
        f"orderbook/{symbol}/"
        f"{datetime.utcnow()"
        f".strftime('%Y%m%d_%H%M')}"
        f".json"
    )

    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=json.dumps(merged),
        ContentType=(
            'application/json'
        )
    )
    return merged

def run(symbol):
    from exchange_collector import (
        collect_all
    )
    raw  = collect_all(symbol)
    return merge_and_save(symbol, raw)
