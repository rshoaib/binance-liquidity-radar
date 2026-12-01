# Binance Liquidity Radar

Research-only live Binance USD-M Futures order-book dashboard. No exchange orders are placed.

## MVP
- Top 10 USD-M perpetual contracts by 24-hour quote volume
- Binance public depth snapshots, open interest and funding rate
- Liquidity walls below and above mid-price (visible resting limit orders, **not** liquidation levels)
- Browser dashboard refreshes every 15 seconds
- Health endpoint and Render deployment

## Run locally
```bash
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
```
Visit http://localhost:8000.

## Limitations
Order-book liquidity can be cancelled or spoofed; snapshots do not predict execution or liquidations. Funding is the current premium-index estimate. Market cap, true liquidation maps, and win rate are not inferred from depth. Paper-trading and entry/SL/TP simulation will be added only with explicit execution assumptions and historical results.

Data: Binance public USD-M Futures API. No API keys needed.


## Combined strategy paper trading (experimental)

The forward-only paper engine dynamically selects the top 10 trading USDT perpetual
contracts by 24-hour quote volume. Every 60 seconds it checks 60 completed 1-minute
candles for typical-price VWAP, requires at least a 10% absolute VWAP gap,
filters extreme funding (absolute rate above 0.5%), requires increasing
open interest relative to the preceding poll, three consecutive trending
completed 15-minute closes, and a 1.25x top-20-level order-book notional
imbalance in the signal direction. A gap above VWAP is evaluated for
long continuation, below VWAP for short continuation. All conditions are
heuristic and unvalidated; **no trade** is the default on missing data.

The dashboard displays each coin's screening outcome and reasons for rejection,
alongside simulated open positions and completed win/loss counts.
Existing paper positions remain monitored when symbols leave the top ten.

This is not a historical backtest of the combined strategy: historical order-book
snapshots and historical point-in-time top-ten membership are not reconstructed.
The separate `/api/paper/backtest` endpoint still tests a **different**
candle-direction strategy, and its win rate must not be attributed to
the combined strategy. No real orders are sent.

**Operational caveats:** Forward simulation is held in process memory and
resets on restart, cannot reliably detect intraminute stop/target touches,
and has no persistent equity curve. Running multiple server workers creates
independent simulators. Deployment, automated tests and live market verification
have not yet been completed.
