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
