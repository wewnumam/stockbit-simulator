# Database Schema

SQLite database (`app/db`). 10 tables, all FK constraints enforced via `PRAGMA foreign_keys = ON`.

## Entity Relationship

```mermaid
erDiagram
    players ||--o{ game_sessions : plays
    scenarios ||--o{ game_sessions : defines
    game_sessions ||--o{ trade_orders : contains
    game_sessions ||--o{ holdings : tracks
    game_sessions ||--o{ portfolio_snapshots : snapshots
    game_sessions ||--o{ telemetry_events : logs
    game_sessions ||--o{ decision_logs : records
    players ||--o{ questionnaires : answers
    stocks ||--o{ trade_orders : trades
    stocks ||--o{ holdings : held
    stocks ||--o{ market_prices : prices
    stocks ||--o{ telemetry_events : views
```

## Tables

### players
| Column | Type | Notes |
|---|---|---|
| player_id | TEXT PK | UUID, app-generated |
| username | VARCHAR(50) UNIQUE | Required |
| age | INTEGER | |
| gender | VARCHAR(20) | |
| education | VARCHAR(100) | |
| investment_experience | VARCHAR(50) | Categorical |
| risk_profile | VARCHAR(30) | Self-assessed |
| created_at | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP |

### scenarios
| Column | Type | Notes |
|---|---|---|
| scenario_id | INTEGER PK | AUTOINCREMENT |
| scenario_name | VARCHAR(100) | |
| market_type | VARCHAR(30) | bull/bear/sideways |
| description | TEXT | |

### game_sessions
| Column | Type | Notes |
|---|---|---|
| session_id | TEXT PK | UUID |
| player_id | TEXT FK → players | |
| scenario_id | INTEGER FK → scenarios | |
| start_time | TIMESTAMP | |
| end_time | TIMESTAMP | Set on summary page |
| total_duration_seconds | INTEGER | Calculated |
| initial_cash | NUMERIC(18,2) | Always Rp 100,000,000 |
| final_cash | NUMERIC(18,2) | Set on summary page |
| created_at | TIMESTAMP | |

### stocks
| Column | Type | Notes |
|---|---|---|
| stock_code | VARCHAR(10) PK | e.g. BBCA |
| company_name | VARCHAR(200) | |
| sector | VARCHAR(100) | |

### market_prices
| Column | Type | Notes |
|---|---|---|
| market_id | INTEGER PK | AUTOINCREMENT |
| stock_code | VARCHAR(10) FK → stocks | |
| datetime | TIMESTAMP | Trading day |
| open/high/low/close | NUMERIC(12,2) | OHLCV candle |
| volume | INTEGER | |

**Index:** `idx_market_stock_datetime (stock_code, datetime)`

### trade_orders
| Column | Type | Notes |
|---|---|---|
| order_id | INTEGER PK | AUTOINCREMENT |
| session_id | TEXT FK → game_sessions | |
| stock_code | VARCHAR(10) FK → stocks | |
| order_time | TIMESTAMP | |
| order_type | VARCHAR(10) | BUY/SELL |
| quantity | INTEGER | Lots |
| price | NUMERIC(12,2) | Execution price |
| total | NUMERIC(18,2) | qty × price |
| status | VARCHAR(20) | Always FILLED |
| execution_time | TIMESTAMP | Instant fill |

### portfolio_snapshots
| Column | Type | Notes |
|---|---|---|
| snapshot_id | INTEGER PK | AUTOINCREMENT |
| session_id | TEXT FK → game_sessions | |
| snapshot_time | TIMESTAMP | |
| cash | NUMERIC(18,2) | |
| asset_value | NUMERIC(18,2) | Holdings market value |
| total_value | NUMERIC(18,2) | cash + asset_value |
| unrealized_profit | NUMERIC(18,2) | |
| realized_profit | NUMERIC(18,2) | |
| drawdown | NUMERIC(18,2) | % from peak |

Captured on every trade and at day-end.

### holdings
| Column | Type | Notes |
|---|---|---|
| holding_id | INTEGER PK | AUTOINCREMENT |
| session_id | TEXT FK → game_sessions | |
| stock_code | VARCHAR(10) FK → stocks | |
| quantity | INTEGER | Current lot count |
| average_price | NUMERIC(12,2) | Weighted avg |
| current_price | NUMERIC(12,2) | Last trade price |

Upserted on each trade (DELETE + INSERT per stock).

### telemetry_events
| Column | Type | Notes |
|---|---|---|
| event_id | INTEGER PK | AUTOINCREMENT |
| session_id | TEXT FK → game_sessions | |
| event_time | TIMESTAMP | |
| event_type | VARCHAR(50) | See event types below |
| stock_code | VARCHAR(10) | Nullable |
| payload | TEXT | JSON string |

**Event types:** `session_start`, `stock_view`, `trade_executed`, `day_advance`, `session_end`, `questionnaire_submitted`

**Indexes:** `idx_event_session`, `idx_event_time`, `idx_event_type`, `idx_event_stock`

### decision_logs
| Column | Type | Notes |
|---|---|---|
| decision_id | INTEGER PK | AUTOINCREMENT |
| session_id | TEXT FK → game_sessions | |
| stock_code | VARCHAR(10) | |
| decision_time | TIMESTAMP | |
| decision | VARCHAR(20) | BUY/SELL |
| confidence | INTEGER | 1-10 slider |
| reason | TEXT | Free-text rationale |

### questionnaires
| Column | Type | Notes |
|---|---|---|
| questionnaire_id | INTEGER PK | AUTOINCREMENT |
| player_id | TEXT FK → players | |
| risk_score | NUMERIC(5,2) | 1-10 self-assessed risk |
| financial_literacy | NUMERIC(5,2) | 1-10 market understanding |
| emotion_score | NUMERIC(5,2) | 1-10 emotional intensity |
| created_at | TIMESTAMP | |

## Price Generation

`seed_data.py` uses a geometric random walk:

```
daily_return = drift + volatility × N(0,1)
drift = 0.0008 (bull)
volatility = 0.015
```

Seeded with `random.seed(42)` for reproducibility. Generates 60 trading days (weekends skipped) starting 2024-01-02.
