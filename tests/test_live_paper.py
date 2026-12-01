import live_paper
from paper_store import PaperStore


def isolated_engine(tmp_path, monkeypatch):
    monkeypatch.setattr(live_paper, 'PaperStore', lambda: PaperStore(str(tmp_path / 'isolated.sqlite3')))
    return live_paper.LivePaperEngine()

def test_forward_open_and_close_target(tmp_path, monkeypatch):
    engine = isolated_engine(tmp_path, monkeypatch)
    engine.step("BTCUSDT", 100, "long", 123)
    assert len(engine.positions) == 1
    engine.step("BTCUSDT", 103, "long", 123)
    assert len(engine.positions) == 0
    assert engine.snapshot()["closed_trades"] == 1
    assert engine.snapshot()["wins"] == 1

def test_no_repeat_signal_candle(tmp_path, monkeypatch):
    engine = isolated_engine(tmp_path, monkeypatch)
    engine.step("BTCUSDT", 100, "long", 123)
    engine.step("BTCUSDT", 90, "long", 123)
    engine.step("BTCUSDT", 100, "long", 123)
    assert engine.snapshot()["closed_trades"] == 1
    assert len(engine.positions) == 0

def test_empty_win_rate(tmp_path, monkeypatch):
    assert isolated_engine(tmp_path, monkeypatch).snapshot()["win_rate_pct"] is None
