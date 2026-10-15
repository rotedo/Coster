import boto3
import json
import importlib
import sys

# Keys load karo
exec(open('main.py').read())

# Agents import karo
import backtester_agent
import order_book_agent
import chart_agent
import news_agent

def run_backtest(strategy, timeframe):
    result = backtester_agent.run(
        strategy=strategy,
        timeframe=timeframe,
        api_key=backtester_key
    )
    return result

def run_order_book(symbol):
    result = order_book_agent.run(
        symbol=symbol,
        api_key=order_book_key
    )
    return result

def run_chart(symbol, timeframe):
    result = chart_agent.run(
        symbol=symbol,
        timeframe=timeframe,
        api_key=chart_key
    )
    return result

def run_news(symbol):
    result = news_agent.run(
        symbol=symbol,
        api_key=news_key
    )
    return result

def send_telegram(message):
    import requests
    url = (
        f"https://api.telegram.org"
        f"/bot{telegram_token}"
        f"/sendMessage"
    )
    requests.post(url, json={
        "chat_id": telegram_chat_id,
        "text": message
    })

def run_all(symbol, strategy, timeframe):
    # Sab agents ek saath chalao
    backtest = run_backtest(strategy, timeframe)
    order    = run_order_book(symbol)
    chart    = run_chart(symbol, timeframe)
    news     = run_news(symbol)

    # Result compile karo
    result = {
        "symbol"   : symbol,
        "backtest" : backtest,
        "order"    : order,
        "chart"    : chart,
        "news"     : news
    }

    # Telegram signal bhejo
    send_telegram(
        f"Signal Ready: {symbol}\n"
        f"Strategy: {strategy}\n"
        f"Backtest PnL: "
        f"{backtest.get('total_pnl', 'N/A')}%"
    )

    return result
