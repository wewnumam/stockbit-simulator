"""Seed SQLite database with synthetic Indonesian stock market data.

Generates 5 IDX stocks × 60 trading days of OHLCV data using a seeded
geometric random walk. Also inserts 3 market scenarios.

Usage:
    cd app && python seed_data.py

Idempotent — safe to re-run.
"""
import sqlite3
import random
import os
from pathlib import Path
from datetime import date, timedelta

_DB_DIR = Path(os.environ.get("STREAMLIT_DB_DIR", str(Path.home() / "data")))
_DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = str(_DB_DIR / "stockbit.db")