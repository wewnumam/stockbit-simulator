"""Seed SQLite database with synthetic Indonesian stock market data.

Generates 5 IDX stocks × 60 trading days of OHLCV data using a seeded
geometric random walk. Also inserts 3 market scenarios.

Usage:
    cd app && python seed_data.py

Overwrites existing market_prices, scenarios, and stocks tables.
Idempotent — safe to re-run.
"""
import sqlite3
import random
import os
from pathlib import Path
from datetime import date, timedelta

_APP_DIR = Path(__file__).resolve().parent
_DB_DIR = Path(os.environ.get("STREAMLIT_DB_DIR", str(Path.home() / "data")))
_DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = str(_DB_DIR / "stockbit.db")

STOCKS = [
    ("BBCA", "Bank Central Asia", "Banking"),
    ("TLKM", "Telkom Indonesia", "Telecom"),
    ("ASII", "Astra International", "Automotive"),
    ("UNVR", "Unilever Indonesia", "Consumer Goods"),
    ("BBRI", "Bank Rakyat Indonesia", "Banking"),
]

SCENARIOS = [
    ("Bull Market Rally", "bull", "A sustained upward trend driven by strong economic growth, rising corporate earnings, and increased investor confidence in the Indonesian market."),
    ("Bear Market Crash", "bear", "A sharp market decline triggered by capital outflows, weakening rupiah, and deteriorating macroeconomic conditions leading to widespread selling pressure."),
    ("Sideways Consolidation", "sideways", "Market trades in a narrow range with no clear directional trend as investors await catalysts amid mixed economic signals and balanced supply-demand dynamics."),
]

# Starting prices and avg daily volumes
STOCK_CONFIG = {
    "BBCA": {"start": 9200, "vol_base": 15_000_000},
    "TLKM": {"start": 3600, "vol_base": 25_000_000},
    "ASII": {"start": 5200, "vol_base": 12_000_000},
    "UNVR": {"start": 3400, "vol_base": 8_000_000},
    "BBRI": {"start": 5700, "vol_base": 20_000_000},
}

TRADING_DAYS = 60
START_DATE = date(2024, 1, 2)


def generate_prices(start_price: float, vol_base: int, n_days: int) -> list[tuple]:
    """Random walk with slight bull drift. Returns list of (date_str, o, h, l, c, vol)."""
    rows = []
    price = start_price
    drift = 0.0008  # ~0.08% daily drift up (bull)
    volatility = 0.015  # 1.5% daily vol

    current_date = START_DATE
    for _ in range(n_days):
        # skip weekends
        while current_date.weekday() >= 5:
            current_date += timedelta(days=1)

        daily_return = drift + volatility * random.gauss(0, 1)
        close = round(price * (1 + daily_return))

        # intraday: open near prev close, high/low around open-close range
        open_price = round(price * (1 + random.gauss(0, 0.005)))
        lo = min(open_price, close) - round(abs(random.gauss(0, price * 0.005)))
        hi = max(open_price, close) + round(abs(random.gauss(0, price * 0.005)))
        lo = max(lo, 1)  # floor

        volume = int(vol_base * (0.5 + random.random()))

        rows.append((current_date.strftime("%Y-%m-%d"), open_price, hi, lo, close, volume))
        price = close
        current_date += timedelta(days=1)

    return rows


def main():
    random.seed(42)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # Clear existing data
    cur.execute("DELETE FROM market_prices")
    cur.execute("DELETE FROM scenarios")
    cur.execute("DELETE FROM stocks")

    # Insert stocks
    cur.executemany("INSERT INTO stocks (stock_code, company_name, sector) VALUES (?, ?, ?)", STOCKS)
    print(f"Inserted {len(STOCKS)} stocks")

    # Insert scenarios
    cur.executemany(
        "INSERT INTO scenarios (scenario_name, market_type, description) VALUES (?, ?, ?)",
        SCENARIOS,
    )
    print(f"Inserted {len(SCENARIOS)} scenarios")

    # Generate and insert market prices
    total = 0
    for code, _, _ in STOCKS:
        cfg = STOCK_CONFIG[code]
        prices = generate_prices(cfg["start"], cfg["vol_base"], TRADING_DAYS)
        cur.executemany(
            "INSERT INTO market_prices (stock_code, datetime, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(code, *row) for row in prices],
        )
        total += len(prices)
        print(f"  {code}: {len(prices)} candles, start={prices[0][1]} end_close={prices[-1][4]}")

    conn.commit()
    print(f"Inserted {total} market_prices rows total")

    # Verify
    for table in ("stocks", "scenarios", "market_prices"):
        count = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: {count} rows")

    conn.close()
    print("Done.")


if __name__ == "__main__":
    main()
