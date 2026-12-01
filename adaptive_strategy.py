"""Conservative per-coin strategy comparison for research and paper trading.

Uses completed OHLCV candles only. Historical scores are in-sample diagnostics,
NOT forward win rates. No live orders are submitted.
"""
from statistics import mean

STRATEGIES = ("trend_following", "mean_reversion", "breakout")
FEE_AND_SLIPPAGE_PCT = 0.12

def _signal(name, history):
    if len(history) < 21:
        return 0
    close = [float(x[4]) for x in history]
    last = close[-1]
    ma_fast = mean(close[-5:])
    ma_slow = mean(close[-20:])
    if name == "trend_following":
        return 1 if last > ma_fast > ma_slow else (-1 if last < ma_fast < ma_slow else 0)
    if name == "mean_reversion":
        deviation = last / ma_slow - 1
        return -1 if deviation > .025 else (1 if deviation < -.025 else 0)
    high = max(float(x[2]) for x in history[-21:-1])
    low = min(float(x[3]) for x in history[-21:-1])
    return 1 if last > high else (-1 if last < low else 0)

def compare_strategies(candles, min_trades=5):
    """Walk-forward, one-bar horizon, no future candles in signal construction.

    Candle layout follows Binance klines: open time, open, high, low, close, volume...
    Signals use history through i-1; returns use close(i-1) to close(i).
    """
    scores = []
    for name in STRATEGIES:
        returns = []
        for i in range(21, len(candles)):
            direction = _signal(name, candles[:i])
            if direction:
                prev = float(candles[i-1][4])
                nxt = float(candles[i][4])
                if prev <= 0:
                    continue
                returns.append(direction * (nxt / prev - 1) * 100 - FEE_AND_SLIPPAGE_PCT)
        n = len(returns)
        scores.append({
            "strategy": name, "trades": n,
            "win_rate_pct": round(100 * sum(r > 0 for r in returns) / n, 2) if n else None,
            "net_return_pct": round(sum(returns), 3),
            "eligible": n >= min_trades and sum(returns) > 0,
        })
    ranked = sorted((s for s in scores if s["eligible"]), key=lambda s: s["net_return_pct"], reverse=True)
    return {
        "selected_strategy": ranked[0]["strategy"] if ranked else None,
        "status": "candidate_only" if ranked else "no_trade",
        "scores": scores,
        "warning": "In-sample historical comparison only. Selection is not validated out-of-sample and must not be used as a live-trading performance claim.",
    }
