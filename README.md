# Stockbit Trading Simulator

Streamlit-based stock trading simulator for research on Indonesian retail investor trading behavior. Collects telemetry, decision logs, and portfolio snapshots for behavioral analysis.

## Quick Start

```bash
cd app
pip install -r requirements.txt
sqlite3 db < stockbit-simulator.sql   # create schema
python seed_data.py                    # seed 5 stocks × 3 scenarios × 60 days
streamlit run app.py
```

## Architecture

```mermaid
graph LR
    subgraph app["app/"]
        A[app.py<br/>Streamlit UI] --> B[seed_data.py<br/>OHLCV generator]
        A --> C[stockbit-simulator.sql<br/>SQLite schema]
        A --> D[(db<br/>runtime)]
    end
```

### User Flow

```mermaid
flowchart LR
    R[Register<br/>demographics] --> S[Select Scenario<br/>bull/bear/sideways]
    S --> T[Trading<br/>60 days]
    T --> SU[Summary + Questionnaire]
```

Each interaction is logged as telemetry. Every trade captures confidence score and free-text rationale.

## Database Schema

See [docs/schema.md](docs/schema.md) for full reference.

**Core tables:** `players`, `game_sessions`, `stocks`, `market_prices`, `trade_orders`, `portfolio_snapshots`, `holdings`, `telemetry_events`, `decision_logs`, `questionnaires`.

## Research Data Collected

| Signal | Source | Purpose |
|---|---|---|
| Demographics | Registration form | Risk profile correlation |
| Trade decisions | Buy/sell form | Behavioral pattern analysis |
| Confidence + rationale | Per-trade slider + text | Decision quality metrics |
| Portfolio snapshots | Every trade + day-end | Risk management patterns |
| View telemetry | Stock tab visits | Attention/attention allocation |
| Post-session survey | Summary page | Self-assessed risk/emotion |

## Stocks

| Code | Company | Sector |
|---|---|---|
| BBCA | Bank Central Asia | Banking |
| TLKM | Telkom Indonesia | Telecom |
| ASII | Astra International | Automotive |
| UNVR | Unilever Indonesia | Consumer Goods |
| BBRI | Bank Rakyat Indonesia | Banking |

## Scenarios

- **Bull Market Rally** — upward drift (~0.08%/day), 1.5% daily volatility
- **Bear Market Crash** — same random walk, user interprets under bear context
- **Sideways Consolidation** — range-bound, no clear trend

Price data is synthetic (seeded random walk), not real market data.

## License

Research use only.
