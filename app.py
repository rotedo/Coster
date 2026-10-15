import streamlit as st
import sys
sys.path.insert(0, '.')
import main  # sari keys load hongi

st.title("🚀 Coaster Dashboard")

st.sidebar.header("Controls")

# Symbol input
symbol = st.sidebar.text_input(
    "Symbol", value="BTC"
)

# Timeframe
timeframe = st.sidebar.selectbox(
    "Timeframe",
    ["1m", "5m", "15m", "1h", "4h", "1d"]
)

# Strategy
strategy = st.sidebar.text_input(
    "Strategy", value="EMA Crossover"
)

st.header("📊 Market Analysis")

col1, col2, col3 = st.columns(3)

with col1:
    st.metric("Symbol", symbol)

with col2:
    st.metric("Timeframe", timeframe)

with col3:
    st.metric("Strategy", strategy)

st.divider()

# Buttons
if st.button("▶ Run Backtest"):
    with st.spinner("Running..."):
        import backtester_agent
        result = backtester_agent.run(
            strategy=strategy,
            timeframe=timeframe,
            api_key=main.backtester_key
        )
        st.json(result)

if st.button("📖 Order Book"):
    with st.spinner("Fetching..."):
        import order_book_agent
        result = order_book_agent.run(
            symbol=symbol,
            api_key=main.order_book_key
        )
        st.json(result)

if st.button("📈 Chart Analysis"):
    with st.spinner("Analyzing..."):
        import chart_agent
        result = chart_agent.run(
            symbol=symbol,
            timeframe=timeframe,
            api_key=main.chart_key
        )
        st.json(result)

if st.button("📰 News"):
    with st.spinner("Fetching news..."):
        import news_agent
        result = news_agent.run(
            symbol=symbol,
            api_key=main.news_key
        )
        st.json(result)

st.divider()
st.caption("Coaster v1.0 — Basic Test")
