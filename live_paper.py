"""In-memory forward paper trading; no exchange credentials or orders.

Single-process educational prototype. Polls public Binance data once per minute.
All prices are observed snapshots, not executable fills. Restart resets history.
"""
import asyncio
from datetime import datetime, timezone
import httpx

BASE = "https://fapi.binance.com"
SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
POLL_SECONDS = 60
FEE_BPS = 4
SLIPPAGE_BPS = 2


def utcnow():
    return datetime.now(timezone.utc).isoformat()


class LivePaperEngine:
    def __init__(self):
        self.positions = {}
        self.closed = []
        self.last_signal_candle = {}
        self.last_poll = None
        self.last_error = None
        self.running = False

    def snapshot(self):
        wins = sum(x["outcome"] == "win" for x in self.closed)
        return {
            "running": self.running,
            "last_poll_utc": self.last_poll,
            "last_error": self.last_error,
            "symbols": list(SYMBOLS),
            "open_positions": list(self.positions.values()),
            "recent_closed": self.closed[-50:],
            "closed_trades": len(self.closed),
            "wins": wins,
            "losses": len(self.closed) - wins,
            "win_rate_pct": round(100 * wins / len(self.closed), 2) if self.closed else None,
            "limitations": "In-memory forward simulation; sampled prices, no live fills, restart erases history.",
        }

    def step(self, symbol, price, signal, candle_id):
        """Signal: long/short/None based only on fully closed candles."""
        price = float(price)
        if price <= 0:
            return
        position = self.positions.get(symbol)
        if position:
            is_long = position["side"] == "long"
            stop_hit = price <= position["stop_loss"] if is_long else price >= position["stop_loss"]
            target_hit = price >= position["take_profit"] if is_long else price <= position["take_profit"]
            if stop_hit or target_hit:
                direction = 1 if is_long else -1
                exit_price = price * (1 - direction * SLIPPAGE_BPS / 10000)
                net_pct = direction * (exit_price / position["entry"] - 1) * 100 - 2 * FEE_BPS / 100
                position.update(exit=exit_price, closed_utc=utcnow(),
                                outcome="loss" if net_pct <= 0 else "win",
                                net_return_pct=round(net_pct, 4))
                self.closed.append(position)
                del self.positions[symbol]
            return
        if signal not in ("long", "short") or self.last_signal_candle.get(symbol) == candle_id:
            return
        direction = 1 if signal == "long" else -1
        entry = price * (1 + direction * SLIPPAGE_BPS / 10000)
        self.positions[symbol] = {
            "symbol": symbol, "side": signal, "entry": entry,
            "stop_loss": entry * (1 - direction * .01),
            "take_profit": entry * (1 + direction * .02),
            "opened_utc": utcnow(), "signal_candle": candle_id,
        }
        self.last_signal_candle[symbol] = candle_id

    async def poll(self, client):
        for symbol in SYMBOLS:
            response = await client.get(BASE + "/fapi/v1/klines",
                                        params={"symbol": symbol, "interval": "15m", "limit": 4})
            response.raise_for_status()
            candles = response.json()
            # The final returned candle may be forming. Use the preceding two.
            if len(candles) < 3:
                continue
            older, newer = candles[-3], candles[-2]
            if float(newer[4]) > float(older[4]):
                signal = "long"
            elif float(newer[4]) < float(older[4]):
                signal = "short"
            else:
                signal = None
            ticker = await client.get(BASE + "/fapi/v1/ticker/price", params={"symbol": symbol})
            ticker.raise_for_status()
            self.step(symbol, ticker.json()["price"], signal, int(newer[0]))
        self.last_poll = utcnow()
        self.last_error = None

    async def run(self):
        self.running = True
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                while True:
                    try:
                        await self.poll(client)
                    except Exception as exc:
                        self.last_error = type(exc).__name__ + ": " + str(exc)[:180]
                    await asyncio.sleep(POLL_SECONDS)
        finally:
            self.running = False


engine = LivePaperEngine()
