# Architecture

## System Overview

Single-process Streamlit app with SQLite backend. No external services.

```mermaid
flowchart LR
    B[Browser UI] <-->|HTTP| S[Streamlit<br/>app.py]
    S <-->|SQL| D[(SQLite<br/>db)]
```

## Page Flow

```mermaid
flowchart LR
    P1[Register<br/>demographics] --> P2[Scenario<br/>pick market context]
    P2 --> P3[Trading<br/>60-day sim]
    P3 --> P4[Summary<br/>results + questionnaire]
```

State machine via `st.session_state.page`. No URL routing.

## Telemetry Pipeline

Every user interaction writes to SQLite in real-time:

```
User Action → app.py function → INSERT into table
```

| Action | Tables Written |
|---|---|
| Register | players |
| Start session | game_sessions, telemetry_events |
| View stock tab | telemetry_events (stock_view) |
| Execute trade | trade_orders, holdings, portfolio_snapshots, telemetry_events, decision_logs |
| Advance day | portfolio_snapshots, telemetry_events |
| End session | game_sessions (update), telemetry_events |
| Submit questionnaire | questionnaires, telemetry_events |

## Key Design Decisions

- **Lot-based trading** — quantities in lots (1 lot = 100 shares implied, but simulator treats 1 lot as 1 unit)
- **Instant fill** — no order book, no slippage. Market orders execute at current close price
- **Average cost basis** — buy updates weighted avg price; sell preserves avg
- **Drawdown tracking** — peak-to-trough % calculated per snapshot
- **Deterministic prices** — `seed(42)` ensures identical data across runs
- **No auth** — username uniqueness is the only identity constraint
