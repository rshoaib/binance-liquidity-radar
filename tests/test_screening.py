from screening import evaluate, top_symbols

def candles(n=60, price=100):
    return [[0, price, price, price, price, 1] for _ in range(n)]

def test_gap_filter_rejects_normal_market():
    result = evaluate(price=100, minute_candles=candles(), funding=0,
                      oi_now=110, oi_before=100,
                      bids=[[99, 100]], asks=[[101, 1]],
                      trend_closes=[98, 99, 100])
    assert result["signal"] is None
    assert "vwap_gap_below_threshold" in result["reasons"]

def test_missing_oi_rejects():
    result = evaluate(price=120, minute_candles=candles(), funding=0,
                      oi_now=100, oi_before=0,
                      bids=[[99, 100]], asks=[[101, 1]],
                      trend_closes=[98, 99, 100])
    assert result["signal"] is None

def test_confirmed_long():
    result = evaluate(price=112, minute_candles=candles(), funding=0.0001,
                      oi_now=110, oi_before=100,
                      bids=[[99, 100]], asks=[[101, 1]],
                      trend_closes=[98, 99, 100])
    assert result["signal"] == "long"

def test_top_volume_only_eligible():
    exchange = {"symbols": [
        {"symbol": "BTCUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "status": "TRADING"},
        {"symbol": "ABCUSDT", "contractType": "CURRENT_QUARTER", "quoteAsset": "USDT", "status": "TRADING"}]}
    assert top_symbols([{"symbol": "ABCUSDT", "quoteVolume": "999"},
                        {"symbol": "BTCUSDT", "quoteVolume": "100"}], exchange) == ["BTCUSDT"]
