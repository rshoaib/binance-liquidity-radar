"""In-memory forward paper trading; no exchange credentials or orders.

Single-process educational prototype. Polls public Binance data once per minute.
All prices are observed snapshots, not executable fills. Restart resets history.
"""
import asyncio
from datetime import datetime, timezone
import httpx
from screening import top_symbols, evaluate
from paper_store import PaperStore

BASE = "https://fapi.binance.com"
SYMBOLS = ()  # Dynamic top-ten selection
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
        self.symbols = []
        self.oi_previous = {}
        self.screening = {}
        self.store = PaperStore()
        saved = self.store.load()
        self.positions = saved.get('positions', {})
        self.closed = saved.get('closed', [])
        self.last_signal_candle = saved.get('last_signal_candle', {})

    def persist(self):
        self.store.save(positions=self.positions, closed=self.closed,
                        last_signal_candle=self.last_signal_candle)

    def snapshot(self):
        wins = sum(x["outcome"] == "win" for x in self.closed)
        return {
            "running": self.running,
            "last_poll_utc": self.last_poll,
            "last_error": self.last_error,
            "symbols": self.symbols,
            "screening": self.screening,
            "open_positions": list(self.positions.values()),
            "recent_closed": self.closed[-50:],
            "closed_trades": len(self.closed),
            "wins": wins,
            "losses": len(self.closed) - wins,
            "win_rate_pct": round(100 * wins / len(self.closed), 2) if self.closed else None,
            "limitations": "SQLite-backed forward simulation; sampled prices, no live fills. Persistent disk required to survive deployment restarts.",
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
                self.persist()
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
        self.persist()

    async def poll(self, client):
        async def get(path, params=None):
            response = await client.get(BASE + path, params=params)
            response.raise_for_status()
            return response.json()

        tickers, exchange = await asyncio.gather(
            get("/fapi/v1/ticker/24hr"), get("/fapi/v1/exchangeInfo"))
        self.symbols = top_symbols(tickers, exchange)
        errors = []
        for symbol in self.symbols:
            try:
                minute, trend, premium, oi, depth, ticker = await asyncio.gather(
                    get("/fapi/v1/klines", {"symbol": symbol, "interval": "1m", "limit": 61}),
                    get("/fapi/v1/klines", {"symbol": symbol, "interval": "15m", "limit": 4}),
                    get("/fapi/v1/premiumIndex", {"symbol": symbol}),
                    get("/fapi/v1/openInterest", {"symbol": symbol}),
                    get("/fapi/v1/depth", {"symbol": symbol, "limit": 20}),
                    get("/fapi/v1/ticker/price", {"symbol": symbol}),
                )
                price = float(ticker["price"])
                self.step(symbol, price, None, None)
                now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                complete_minute = [x for x in minute if int(x[6]) < now_ms]
                complete_trend = [x for x in trend if int(x[6]) < now_ms]
                oi_now = float(oi["openInterest"])
                oi_before = self.oi_previous.get(symbol)
                self.oi_previous[symbol] = oi_now
                if oi_before is None:
                    self.screening[symbol] = {"signal": None, "reasons": ["awaiting_oi_baseline"]}
                    continue
                decision = evaluate(
                    price=price, minute_candles=complete_minute,
                    funding=premium["lastFundingRate"],
                    oi_now=oi_now, oi_before=oi_before,
                    bids=depth["bids"], asks=depth["asks"],
                    trend_closes=[x[4] for x in complete_trend])
                self.screening[symbol] = decision
                if decision["signal"] and complete_trend:
                    self.step(symbol, price, decision["signal"], int(complete_trend[-1][0]))
            except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
                self.screening[symbol] = {"signal": None, "reasons": ["market_data_error"]}
                errors.append(symbol + ": " + type(exc).__name__)
        # Continue managing existing positions even if a symbol leaves the top ten.
        for symbol in set(self.positions) - set(self.symbols):
            try:
                ticker = await get("/fapi/v1/ticker/price", {"symbol": symbol})
                self.step(symbol, ticker["price"], None, None)
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                errors.append(symbol + ": position_monitor_" + type(exc).__name__)
        self.last_poll = utcnow()
        self.last_error = "; ".join(errors[:5]) if errors else None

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
