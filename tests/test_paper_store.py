from paper_store import PaperStore

def test_paper_state_survives_store_reopen(tmp_path):
    path = str(tmp_path / "paper.sqlite3")
    first = PaperStore(path)
    first.save(positions={"BTCUSDT": {"entry": 100}}, closed=[{"outcome": "win"}],
               last_signal_candle={"BTCUSDT": 123})
    second = PaperStore(path)
    saved = second.load()
    assert saved["positions"]["BTCUSDT"]["entry"] == 100
    assert saved["closed"][0]["outcome"] == "win"
    assert saved["last_signal_candle"]["BTCUSDT"] == 123
