from paper import simulate

def test_no_signal_no_trades():
    candles = [[100, 101, 99, 100]] * 10
    result = simulate(candles)
    assert result["closed_trades"] == 0
    assert result["win_rate_pct"] is None

def test_stop_first_on_collision():
    candles = [
        [100, 101, 99, 100],
        [100, 102, 99, 101],
        [100, 105, 95, 100],
    ]
    result = simulate(candles)
    assert result["closed_trades"] == 1
    assert result["losses"] == 1

def test_invalid_risk_rejected():
    try:
        simulate([], stop_pct=0)
    except ValueError:
        return
    assert False
