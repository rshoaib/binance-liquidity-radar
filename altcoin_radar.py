"""Read-only adaptive altcoin VWAP and strategy research endpoint."""
import asyncio
from datetime import datetime, timezone
import httpx
from fastapi import APIRouter, HTTPException
from adaptive_strategy import compare_strategies

router = APIRouter()
BASE = "https://fapi.binance.com"
_cache = {"at": 0, "data": None}
_lock = asyncio.Lock()

async def fetch(client, path, params=None):
    r = await client.get(BASE + path, params=params)
    r.raise_for_status()
    return r.json()

@router.get("/api/altcoin-strategies")
async def altcoin_strategies():
    async with _lock:
        now = datetime.now(timezone.utc).timestamp()
        if _cache["data"] is not None and now - _cache["at"] < 120:
            return _cache["data"]
        try:
            async with httpx.AsyncClient(timeout=18) as client:
                tickers, info = await asyncio.gather(fetch(client, "/fapi/v1/ticker/24hr"), fetch(client, "/fapi/v1/exchangeInfo"))
                eligible = {s["symbol"] for s in info["symbols"] if s.get("contractType") == "PERPETUAL" and s.get("quoteAsset") == "USDT" and s.get("status") == "TRADING"}
                ranked = sorted((t for t in tickers if t.get("symbol") in eligible and t["symbol"] not in ("BTCUSDT", "ETHUSDT") and float(t.get("quoteVolume", 0)) >= 10000000), key=lambda t: float(t["quoteVolume"]), reverse=True)[:40]
                semaphore = asyncio.Semaphore(4)
                async def inspect(t):
                    async with semaphore:
                        try:
                            candles = await fetch(client, "/fapi/v1/klines", {"symbol": t["symbol"], "interval": "1m", "limit": 241})
                            ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                            closed = [c for c in candles if int(c[6]) < ms]
                            if len(closed) < 120:
                                return None
                            last60 = closed[-60:]
                            volume = sum(float(c[5]) for c in last60)
                            if volume <= 0:
                                return None
                            vwap = sum((float(c[2])+float(c[3])+float(c[4]))/3 * float(c[5]) for c in last60)/volume
                            price = float(t["lastPrice"])
                            gap = (price/vwap-1)*100
                            if abs(gap) < 10:
                                return None
                            return {"symbol": t["symbol"], "price": price, "vwap_1h": round(vwap, 9), "gap_pct": round(gap, 3), "quote_volume_24h": float(t["quoteVolume"]), "historical": compare_strategies(closed), "paper_trade": "not_connected"}
                        except (httpx.HTTPError, ValueError, KeyError, IndexError, ZeroDivisionError):
                            return None
                results = await asyncio.gather(*(inspect(t) for t in ranked))
                coins = sorted((x for x in results if x), key=lambda x: abs(x["gap_pct"]), reverse=True)[:10]
                data = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "coins": coins, "scanned": len(ranked), "min_gap_pct": 10, "status": "research_only", "note": "Scans top 40 liquid altcoins, not every Binance contract. Historical strategy scores are in-sample; no automatic paper trades from this endpoint."}
                _cache.update(at=now, data=data)
                return data
        except httpx.HTTPError as exc:
            if _cache["data"] is not None:
                return {**_cache["data"], "stale": True}
            raise HTTPException(502, "Binance data temporarily unavailable") from exc
