-- Aktifkan Foreign Keys (wajib dijalankan di SQLite)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS players (
    -- UUID disimpan sebagai TEXT di SQLite. 
    -- UUID harus di-generate dari sisi aplikasi saat melakukan INSERT.
    player_id TEXT PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,

    age INTEGER,
    gender VARCHAR(20),

    education VARCHAR(100),
    investment_experience VARCHAR(50),
    risk_profile VARCHAR(30),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS scenarios (
    -- SERIAL diganti menjadi INTEGER PRIMARY KEY AUTOINCREMENT
    scenario_id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_name VARCHAR(100),
    market_type VARCHAR(30),
    description TEXT
);

CREATE TABLE IF NOT EXISTS game_sessions (
    session_id TEXT PRIMARY KEY,

    player_id TEXT NOT NULL REFERENCES players(player_id),

    scenario_id INTEGER REFERENCES scenarios(scenario_id),

    start_time TIMESTAMP,
    end_time TIMESTAMP,

    total_duration_seconds INTEGER,

    initial_cash NUMERIC(18,2),
    final_cash NUMERIC(18,2),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS stocks (
    stock_code VARCHAR(10) PRIMARY KEY,
    company_name VARCHAR(200),
    sector VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS market_prices (

    market_id INTEGER PRIMARY KEY AUTOINCREMENT,

    stock_code VARCHAR(10)
        REFERENCES stocks(stock_code),

    datetime TIMESTAMP,

    open NUMERIC(12,2),
    high NUMERIC(12,2),
    low NUMERIC(12,2),
    close NUMERIC(12,2),

    volume INTEGER
);

CREATE INDEX IF NOT EXISTS idx_market_stock_datetime
ON market_prices(stock_code, datetime);

CREATE TABLE IF NOT EXISTS trade_orders (

    order_id INTEGER PRIMARY KEY AUTOINCREMENT,

    session_id TEXT
        REFERENCES game_sessions(session_id),

    stock_code VARCHAR(10)
        REFERENCES stocks(stock_code),

    order_time TIMESTAMP,

    order_type VARCHAR(10),

    quantity INTEGER,

    price NUMERIC(12,2),

    total NUMERIC(18,2),

    status VARCHAR(20),

    execution_time TIMESTAMP
);

CREATE TABLE IF NOT EXISTS portfolio_snapshots (

    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,

    session_id TEXT
        REFERENCES game_sessions(session_id),

    snapshot_time TIMESTAMP,

    cash NUMERIC(18,2),

    asset_value NUMERIC(18,2),

    total_value NUMERIC(18,2),

    unrealized_profit NUMERIC(18,2),

    realized_profit NUMERIC(18,2),

    drawdown NUMERIC(18,2)
);

CREATE TABLE IF NOT EXISTS holdings (

    holding_id INTEGER PRIMARY KEY AUTOINCREMENT,

    session_id TEXT
        REFERENCES game_sessions(session_id),

    stock_code VARCHAR(10)
        REFERENCES stocks(stock_code),

    quantity INTEGER,

    average_price NUMERIC(12,2),

    current_price NUMERIC(12,2)
);

CREATE TABLE IF NOT EXISTS telemetry_events (

    event_id INTEGER PRIMARY KEY AUTOINCREMENT,

    session_id TEXT
        REFERENCES game_sessions(session_id),

    event_time TIMESTAMP,

    event_type VARCHAR(50),

    stock_code VARCHAR(10),

    -- JSONB diganti menjadi TEXT karena SQLite memproses JSON dalam bentuk teks
    payload TEXT
);

CREATE TABLE IF NOT EXISTS decision_logs (

    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,

    session_id TEXT
        REFERENCES game_sessions(session_id),

    stock_code VARCHAR(10),

    decision_time TIMESTAMP,

    decision VARCHAR(20),

    confidence INTEGER,

    reason TEXT
);

CREATE TABLE IF NOT EXISTS questionnaires (

    questionnaire_id INTEGER PRIMARY KEY AUTOINCREMENT,

    player_id TEXT
        REFERENCES players(player_id),

    risk_score NUMERIC(5,2),

    financial_literacy NUMERIC(5,2),

    emotion_score NUMERIC(5,2),

    created_at TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_event_session
ON telemetry_events(session_id);

CREATE INDEX IF NOT EXISTS idx_event_time
ON telemetry_events(event_time);

CREATE INDEX IF NOT EXISTS idx_event_type
ON telemetry_events(event_type);

CREATE INDEX IF NOT EXISTS idx_event_stock
ON telemetry_events(stock_code);

CREATE INDEX IF NOT EXISTS idx_trade_session
ON trade_orders(session_id);

CREATE INDEX IF NOT EXISTS idx_snapshot_session
ON portfolio_snapshots(session_id);