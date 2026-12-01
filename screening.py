"""Conservative screening: missing data always means no entry.

VWAP uses 60 completed one-minute candles; funding is a contextual filter,
not a directional signal. Order-book walls are not liquidation levels.
"""
from datetime import datetime, timezone

MIN_GAP_PCT = 10.0
MAX_ABS_FUNDING = 0.005  # 0.5%: reject extreme funding
MIN_OI_CHANGE_PCT = 0.0
WALL_RATIO = 1.25


def top_symbols(tickers, exchange, count=10):
    eligible = {s["symbol"] for s in exchange["symbols"]
                if s.get("contractType") == "PERPETUAL"
                and s.get("quoteAsset") == "USDT"
                and s.get("status") == "TRADING"}
    ranked = sorted((t for t in tickers if t.get("symbol") in eligible),
                    key=lambda t: float(t.get("quoteVolume", 0)), reverse=True)
    return [t["symbol"] for t in ranked[:count]]


def evaluate(*, price, minute_candles, funding, oi_now, oi_before,
             bids, asks, trend_closes):
    """Return a signal only when every mandatory input supports it.

    OI change compares current OI with a previously sampled value.
    Depth uses comparable first 20 levels on each side.
    """
    result = {"signal": None, "reasons": [], "vwap": None, "gap_pct": None,
              "oi_change_pct": None, "funding_rate": None}
    if len(minute_candles) < 60 or len(trend_closes) < 3 or not bids or not asks:
        result["reasons"].append("insufficient_market_data")
        return result
    try:
        price, funding, oi_now, oi_before = map(float, (price, funding, oi_now, oi_before))
        volume = sum(float(c[5]) for c in minute_candles[-60:])
        if price <= 0 or volume <= 0 or oi_before <= 0:
            raise ValueError("invalid values")
        vwap = sum(((float(c[2]) + float(c[3]) + float(c[4])) / 3) * float(c[5])
                   for c in minute_candles[-60:]) / volume
        gap = (price / vwap - 1) * 100
        oi_delta = (oi_now / oi_before - 1) * 100
        result.update(vwap=vwap, gap_pct=round(gap, 4),
                      oi_change_pct=round(oi_delta, 4), funding_rate=funding)
        if abs(gap) < MIN_GAP_PCT:
            result["reasons"].append("vwap_gap_below_threshold")
        if abs(funding) > MAX_ABS_FUNDING:
            result["reasons"].append("funding_extreme")
        if oi_delta <= MIN_OI_CHANGE_PCT:
            result["reasons"].append("oi_not_increasing")
        # Momentum continuation only; avoid claiming that a gap predicts reversal.
        closes = list(map(float, trend_closes[-3:]))
        side = "long" if gap > 0 else "short"
        trending = closes[0] < closes[1] < closes[2] if side == "long" else closes[0] > closes[1] > closes[2]
        if not trending:
            result["reasons"].append("trend_not_confirmed")
        bid_usdt = sum(float(p)*float(q) for p,q in bids[:20])
        ask_usdt = sum(float(p)*float(q) for p,q in asks[:20])
        if (side == "long" and bid_usdt < WALL_RATIO * ask_usdt) or (
                side == "short" and ask_usdt < WALL_RATIO * bid_usdt):
            result["reasons"].append("depth_imbalance_not_confirmed")
        if not result["reasons"]:
            result["signal"] = side
    except (ValueError, TypeError, IndexError, ZeroDivisionError):
        result["reasons"].append("invalid_market_data")
    return result
