"""Conservative, deterministic candle-based paper trade simulator.

No exchange order placement. Intrabar SL/TP collision is counted as SL.
"""
from dataclasses import dataclass, asdict


@dataclass
class Trade:
    side: str
    entry: float
    stop_loss: float
    take_profit: float
    exit: float
    outcome: str
    net_return_pct: float


def simulate(candles, *, side="long", risk_reward=2.0, stop_pct=1.0, fee_bps=4.0, slippage_bps=2.0):
    """Each candle: [open, high, low, close]. Enter next candle open after
    preceding candle closes above/below previous close. One position at a time.
    Only completed trades contribute to win rate.
    """
    if side not in ("long", "short"):
        raise ValueError("side must be long or short")
    if not (0 < stop_pct <= 20 and 0 < risk_reward <= 10):
        raise ValueError("invalid risk settings")
    if not (0 <= fee_bps <= 100 and 0 <= slippage_bps <= 100):
        raise ValueError("invalid cost assumptions")
    trades = []
    i = 2
    while i < len(candles):
        prev, prior = candles[i - 1], candles[i - 2]
        signal = prev[3] > prior[3] if side == "long" else prev[3] < prior[3]
        if not signal:
            i += 1
            continue
        raw_entry = float(candles[i][0])
        if raw_entry <= 0:
            i += 1
            continue
        direction = 1 if side == "long" else -1
        entry = raw_entry * (1 + direction * slippage_bps / 10000)
        stop = entry * (1 - direction * stop_pct / 100)
        target = entry * (1 + direction * stop_pct * risk_reward / 100)
        closed = False
        for j in range(i, len(candles)):
            _, high, low, _ = map(float, candles[j])
            hit_stop = low <= stop if side == "long" else high >= stop
            hit_target = high >= target if side == "long" else low <= target
            if hit_stop or hit_target:
                # Assume stop executes first when both touched in same candle.
                outcome = "loss" if hit_stop else "win"
                exit_raw = stop if hit_stop else target
                exit_price = exit_raw * (1 - direction * slippage_bps / 10000)
                net_pct = direction * (exit_price / entry - 1) * 100 - 2 * fee_bps / 100
                trades.append(asdict(Trade(side, entry, stop, target, exit_price, outcome, round(net_pct, 4))))
                i = j + 1
                closed = True
                break
        if not closed:
            break  # Open trade excluded; no mark-to-market win assumption.
    wins = sum(t["outcome"] == "win" for t in trades)
    return {
        "closed_trades": len(trades),
        "wins": wins,
        "losses": len(trades) - wins,
        "win_rate_pct": round(wins / len(trades) * 100, 2) if trades else None,
        "average_net_return_pct": round(sum(t["net_return_pct"] for t in trades) / len(trades), 4) if trades else None,
        "trades": trades,
        "assumptions": {
            "signal": "Previous close direction vs prior close",
            "entry": "Next candle open with slippage",
            "stop_pct": stop_pct,
            "risk_reward": risk_reward,
            "fee_bps_per_side": fee_bps,
            "slippage_bps_per_side": slippage_bps,
            "same_candle_stop_and_target": "stop first",
            "scope": "Retrospective candle simulation, not live paper execution",
        },
    }
