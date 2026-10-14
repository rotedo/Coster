import pandas as pd
import numpy as np
import glob
import json

# ─────────────────────────────
# LOAD DATA
# ─────────────────────────────
files = sorted(glob.glob('backtest_data/*.csv'))

df = pd.concat([pd.read_csv(f) for f in files])
df['timestamp'] = pd.to_datetime(df['timestamp'])
df = df.sort_values('timestamp').reset_index(drop=True)
df = df.set_index('timestamp')

# ─────────────────────────────
# AGENT FILLS THESE 3 ONLY
# ─────────────────────────────

TIMEFRAME = ""

STRATEGY = ""

RISK_MANAGEMENT = ""

# ─────────────────────────────
# RESAMPLE
# ─────────────────────────────
df = df.resample(TIMEFRAME).agg({
    'open'  : 'first',
    'high'  : 'max',
    'low'   : 'min',
    'close' : 'last',
    'volume': 'sum'
}).dropna().reset_index()

# ─────────────────────────────
# SIGNALS — AGENT FILLS THIS
# ─────────────────────────────
df['signal'] = 0
df['entry']  = np.nan
df['exit']   = np.nan
df['sl']     = np.nan
df['tp']     = np.nan

# ─────────────────────────────
# RESULTS
# ─────────────────────────────
trades     = df[df['signal'] == 1].copy()
pnl        = ((trades['tp'] - trades['entry']) / trades['entry'] * 100)
total      = len(trades)
wins       = pnl[pnl > 0]
cumulative = pnl.cumsum()
max_dd     = round((cumulative.cummax() - cumulative).max(), 2)

results = {
    "total_trades" : total,
    "win_rate"     : round(len(wins) / total * 100, 2),
    "total_pnl"    : round(pnl.sum(), 2),
    "best_trade"   : round(pnl.max(), 2),
    "worst_trade"  : round(pnl.min(), 2),
    "max_drawdown" : max_dd
}

print(json.dumps(results, indent=2))
