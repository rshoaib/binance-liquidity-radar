import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from paper import simulate
from live_paper import engine
from altcoin_radar import router as altcoin_router

BASE = "https://fapi.binance.com"
@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(engine.run())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

app = FastAPI(title="Binance Liquidity Radar", version="0.2.0", lifespan=lifespan)
app.include_router(altcoin_router)


@app.get("/api/paper/live")
async def live_paper_status():
    return engine.snapshot()


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
async def index():
    return Path(__file__).with_name("index.html").read_text(encoding="utf-8")


async def fetch(client, path, params=None):
    response = await client.get(BASE + path, params=params)
    response.raise_for_status()
    return response.json()


@app.get("/api/radar")
async def radar():
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            tickers, exchange = await asyncio.gather(
                fetch(client, "/fapi/v1/ticker/24hr"),
                fetch(client, "/fapi/v1/exchangeInfo"),
            )
            eligible = {
                s["symbol"] for s in exchange["symbols"]
                if s.get("contractType") == "PERPETUAL"
                and s.get("quoteAsset") == "USDT"
                and s.get("status") == "TRADING"
            }
            ranked = sorted(
                (t for t in tickers if t["symbol"] in eligible),
                key=lambda t: float(t["quoteVolume"]),
                reverse=True,
            )[:10]

            async def load(t):
                symbol = t["symbol"]
                depth, oi, premium = await asyncio.gather(
                    fetch(client, "/fapi/v1/depth", {"symbol": symbol, "limit": 100}),
                    fetch(client, "/fapi/v1/openInterest", {"symbol": symbol}),
                    fetch(client, "/fapi/v1/premiumIndex", {"symbol": symbol}),
                )
                bids = [(float(p), float(q)) for p, q in depth["bids"]]
                asks = [(float(p), float(q)) for p, q in depth["asks"]]
                mid = (bids[0][0] + asks[0][0]) / 2
                def walls(levels):
                    return sorted(
                        ({"price": p, "quantity": q, "notional_usdt": round(p*q, 2)}
                         for p, q in levels),
                        key=lambda x: x["notional_usdt"],
                        reverse=True,
                    )[:5]
                return {
                    "symbol": symbol,
                    "last_price": float(t["lastPrice"]),
                    "mid_price": mid,
                    "quote_volume_24h": float(t["quoteVolume"]),
                    "open_interest_contracts": float(oi["openInterest"]),
                    "funding_rate": float(premium["lastFundingRate"]),
                    "bid_walls": walls(bids),
                    "ask_walls": walls(asks),
                    "depth_update_id": depth["lastUpdateId"],
                }
            results = await asyncio.gather(*(load(t) for t in ranked), return_exceptions=True)
            coins = [r for r in results if not isinstance(r, Exception)]
            errors = [str(r) for r in results if isinstance(r, Exception)]
            if not coins:
                raise HTTPException(502, "Binance market data unavailable")
            return {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "coins": coins,
                "partial_errors": len(errors),
                "disclaimer": "Visible resting orders are not liquidation levels or trade signals.",
            }
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Upstream Binance request failed: {type(exc).__name__}") from exc


@app.get("/api/paper/backtest")
async def paper_backtest(symbol: str = "BTCUSDT", interval: str = "15m", side: str = "long", limit: int = 500):
    """Historical simulation only; no Binance orders are submitted."""
    if not (symbol.isascii() and symbol.isalnum() and symbol.endswith("USDT") and 5 <= len(symbol) <= 20):
        raise HTTPException(400, "Invalid USDT symbol")
    if interval not in {"5m", "15m", "1h", "4h"} or side not in {"long", "short"} or not 50 <= limit <= 1000:
        raise HTTPException(400, "Invalid simulation parameters")
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            data = await fetch(client, "/fapi/v1/klines", {"symbol": symbol, "interval": interval, "limit": limit})
        # Exclude current unfinished candle based on Binance candle close timestamp.
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        closed = [x for x in data if int(x[6]) < now_ms]
        candles = [[float(x[i]) for i in (1, 2, 3, 4)] for x in closed]
        result = simulate(candles, side=side)
        return {"symbol": symbol, "interval": interval, "candles_used": len(candles), **result}
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Binance historical data unavailable: {type(exc).__name__}") from exc
