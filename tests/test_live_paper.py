from live_paper import LivePaperEngine

def test_forward_open_and_close_target():
    engine = LivePaperEngine()
    engine.step("BTCUSDT", 100, "long", 123)
    assert len(engine.positions) == 1
    engine.step("BTCUSDT", 103, "long", 123)
    assert len(engine.positions) == 0
    assert engine.snapshot()["closed_trades"] == 1
    assert engine.snapshot()["wins"] == 1

def test_no_repeat_signal_candle():
    engine = LivePaperEngine()
    engine.step("BTCUSDT", 100, "long", 123)
    engine.step("BTCUSDT", 90, "long", 123)
    engine.step("BTCUSDT", 100, "long", 123)
    assert engine.snapshot()["closed_trades"] == 1
    assert len(engine.positions) == 0

def test_empty_win_rate():
    assert LivePaperEngine().snapshot()["win_rate_pct"] is None
