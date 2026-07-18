"""
Stockbit Trading Simulator — Streamlit App

A research tool for studying Indonesian retail investor trading behavior.
Simulates a 60-day stock market with 5 IDX-listed stocks across 3 market
scenarios (bull/bear/sideways). Logs every interaction for behavioral analysis.

Pages: Register → Scenario Select → Trading → Summary + Questionnaire

Usage:
    streamlit run app.py

Requires: SQLite database at `db` (create with stockbit-simulator.sql,
          populate with seed_data.py). See README.md for setup.
"""

import streamlit as st
import sqlite3
import pandas as pd
import plotly.graph_objects as go
import uuid
import json
import os
from pathlib import Path
from datetime import datetime, timedelta
from contextlib import contextmanager

# Writable DB location — source mount is read-only on Streamlit Cloud
_APP_DIR = Path(__file__).resolve().parent
_DB_DIR = Path(os.environ.get("STREAMLIT_DB_DIR", str(Path.home() / "data")))
_DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = str(_DB_DIR / "stockbit.db")


# ── Auto-init DB (schema + seed) ────────────────────────────
def _init_db():
    """Create tables and seed data if DB is empty. Idempotent."""
    schema_sql = (_APP_DIR / "stockbit-simulator.sql").read_text()
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(schema_sql)
    # Check if seeds are needed
    count = conn.execute("SELECT COUNT(*) FROM stocks").fetchone()[0]
    if count == 0:
        conn.close()
        # Reuse seed logic inline to avoid import path issues
        import random as _rng
        from datetime import date as _date, timedelta as _td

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
        STOCK_CONFIG = {
            "BBCA": {"start": 9200, "vol_base": 15_000_000},
            "TLKM": {"start": 3600, "vol_base": 25_000_000},
            "ASII": {"start": 5200, "vol_base": 12_000_000},
            "UNVR": {"start": 3400, "vol_base": 8_000_000},
            "BBRI": {"start": 5700, "vol_base": 20_000_000},
        }
        START_DATE = _date(2024, 1, 2)

        conn = sqlite3.connect(DB_PATH)
        _rng.seed(42)
        conn.executemany("INSERT INTO stocks (stock_code, company_name, sector) VALUES (?, ?, ?)", STOCKS)
        conn.executemany("INSERT INTO scenarios (scenario_name, market_type, description) VALUES (?, ?, ?)", SCENARIOS)
        for code, _, _ in STOCKS:
            cfg = STOCK_CONFIG[code]
            price = cfg["start"]
            rows = []
            d = START_DATE
            for _ in range(60):
                while d.weekday() >= 5:
                    d += _td(days=1)
                ret = 0.0008 + 0.015 * _rng.gauss(0, 1)
                close = round(price * (1 + ret))
                op = round(price * (1 + _rng.gauss(0, 0.005)))
                lo = min(op, close) - round(abs(_rng.gauss(0, price * 0.005)))
                hi = max(op, close) + round(abs(_rng.gauss(0, price * 0.005)))
                lo = max(lo, 1)
                vol = int(cfg["vol_base"] * (0.5 + _rng.random()))
                rows.append((code, d.strftime("%Y-%m-%d"), op, hi, lo, close, vol))
                price = close
                d += _td(days=1)
            conn.executemany("INSERT INTO market_prices (stock_code, datetime, open, high, low, close, volume) VALUES (?,?,?,?,?,?,?)", rows)
        conn.commit()
        conn.close()


_init_db()


# ── DB helpers ──────────────────────────────────────────────

@contextmanager
def get_db():  # noqa: E302 — section separator above
    """Context manager yielding a connection with FK enforcement and auto-commit."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def log_telemetry(session_id: str, event_type: str, stock_code: str = None, payload: dict = None):
    """Fire-and-forget telemetry event."""
    with get_db() as conn:
        conn.execute(
            "INSERT INTO telemetry_events (session_id, event_time, event_type, stock_code, payload) VALUES (?,?,?,?,?)",
            (session_id, datetime.now().isoformat(), event_type, stock_code, json.dumps(payload or {})),
        )


def log_decision(session_id: str, stock_code: str, decision: str, confidence: int, reason: str):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO decision_logs (session_id, stock_code, decision_time, decision, confidence, reason) VALUES (?,?,?,?,?,?)",
            (session_id, stock_code, datetime.now().isoformat(), decision, confidence, reason),
        )


def save_snapshot(session_id: str, cash: float, holdings_val: float, realized: float, unrealized: float):
    total = cash + holdings_val
    # Calculate drawdown from peak
    with get_db() as conn:
        row = conn.execute(
            "SELECT MAX(total_value) FROM portfolio_snapshots WHERE session_id=?", (session_id,)
        ).fetchone()
        peak = row[0] if row and row[0] else total
        if total > peak:
            peak = total
        drawdown = ((peak - total) / peak * 100) if peak > 0 else 0

        conn.execute(
            """INSERT INTO portfolio_snapshots
               (session_id, snapshot_time, cash, asset_value, total_value, unrealized_profit, realized_profit, drawdown)
               VALUES (?,?,?,?,?,?,?,?)""",
            (session_id, datetime.now().isoformat(), cash, holdings_val, total, unrealized, realized, drawdown),
        )


# ── Init session state ─────────────────────────────────────

def init_state():
    defaults = {
        "page": "register",       # register -> scenario -> trading -> summary
        "player_id": None,
        "username": None,
        "session_id": None,
        "scenario_id": None,
        "cash": 100_000_000.0,    # 100 juta IDR
        "initial_cash": 100_000_000.0,
        "holdings": {},           # {stock_code: {"qty": int, "avg_price": float}}
        "realized_pnl": 0.0,
        "day_index": 0,           # current day in simulation
        "max_days": 60,
        "selected_stock": None,
        "trade_history": [],
        "session_start": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


init_state()


# ── Page config ─────────────────────────────────────────────

st.set_page_config(page_title="Stockbit Simulator", page_icon="📈", layout="wide")


# ── Load market data ────────────────────────────────────────

@st.cache_data
def load_stocks():
    with get_db() as conn:
        return pd.read_sql("SELECT * FROM stocks", conn)

@st.cache_data
def load_scenarios():
    with get_db() as conn:
        return pd.read_sql("SELECT * FROM scenarios", conn)

@st.cache_data
def load_prices():
    with get_db() as conn:
        df = pd.read_sql("SELECT * FROM market_prices ORDER BY stock_code, datetime", conn)
    df["datetime"] = pd.to_datetime(df["datetime"])
    return df


# ── Formatting ──────────────────────────────────────────────

def fmt_idr(val):
    """Format number as IDR."""
    if abs(val) >= 1e9:
        return f"Rp {val/1e9:,.2f} B"
    if abs(val) >= 1e6:
        return f"Rp {val/1e6:,.1f} jt"
    return f"Rp {val:,.0f}"


def fmt_pct(val):
    sign = "+" if val >= 0 else ""
    return f"{sign}{val:.2f}%"


# ════════════════════════════════════════════════════════════
# PAGE 1: Registration & Demographics
# ════════════════════════════════════════════════════════════

def page_register():
    st.title("📈 Stockbit Trading Simulator")
    st.markdown("### Registrasi Peserta Penelitian")
    st.info("Data ini digunakan untuk keperluan penelitian. Semua data bersifat anonim dan rahasia.")

    with st.form("registration"):
        username = st.text_input("Username (unik)", max_chars=50)
        col1, col2 = st.columns(2)
        with col1:
            age = st.number_input("Usia", min_value=17, max_value=80, value=25)
            gender = st.selectbox("Jenis Kelamin", ["Laki-laki", "Perempuan", "Lainnya"])
        with col2:
            education = st.selectbox("Pendidikan Terakhir", [
                "SMA/SMK", "D3", "S1", "S2", "S3", "Lainnya"
            ])
            experience = st.selectbox("Pengalaman Investasi", [
                "Belum pernah", "< 1 tahun", "1-3 tahun", "3-5 tahun", "> 5 tahun"
            ])
        risk_profile = st.selectbox("Profil Risiko (self-assessed)", [
            "Konservatif", "Moderat", "Agresif"
        ])
        submitted = st.form_submit_button("Mulai Simulasi", use_container_width=True)

    if submitted:
        if not username.strip():
            st.error("Username wajib diisi.")
            return

        player_id = str(uuid.uuid4())
        try:
            with get_db() as conn:
                conn.execute(
                    """INSERT INTO players (player_id, username, age, gender, education, investment_experience, risk_profile)
                       VALUES (?,?,?,?,?,?,?)""",
                    (player_id, username.strip(), age, gender, education, experience, risk_profile),
                )
        except sqlite3.IntegrityError:
            st.error("Username sudah terdaftar. Gunakan username lain.")
            return

        st.session_state.player_id = player_id
        st.session_state.username = username.strip()
        st.session_state.page = "scenario"
        st.rerun()


# ════════════════════════════════════════════════════════════
# PAGE 2: Scenario Selection
# ════════════════════════════════════════════════════════════

def page_scenario():
    st.title("📊 Pilih Skenario Pasar")
    scenarios = load_scenarios()

    if scenarios.empty:
        st.error("Belum ada skenario. Jalankan seed_data.py terlebih dahulu.")
        return

    for _, s in scenarios.iterrows():
        with st.container(border=True):
            col1, col2 = st.columns([3, 1])
            with col1:
                st.subheader(s["scenario_name"])
                st.write(s["description"])
                st.caption(f"Tipe pasar: **{s['market_type']}**")
            with col2:
                if st.button("Pilih", key=f"scn_{s['scenario_id']}", use_container_width=True):
                    session_id = str(uuid.uuid4())
                    now = datetime.now().isoformat()
                    with get_db() as conn:
                        conn.execute(
                            """INSERT INTO game_sessions (session_id, player_id, scenario_id, start_time, initial_cash)
                               VALUES (?,?,?,?,?)""",
                            (session_id, st.session_state.player_id, s["scenario_id"], now, st.session_state.cash),
                        )
                    st.session_state.session_id = session_id
                    st.session_state.scenario_id = s["scenario_id"]
                    st.session_state.session_start = now
                    st.session_state.page = "trading"
                    log_telemetry(session_id, "session_start", payload={"scenario_id": int(s["scenario_id"])})
                    st.rerun()


# ════════════════════════════════════════════════════════════
# PAGE 3: Trading Simulation
# ════════════════════════════════════════════════════════════

def page_trading():
    prices_df = load_prices()
    stocks_df = load_stocks()
    sid = st.session_state.session_id
    day = st.session_state.day_index

    if prices_df.empty or stocks_df.empty:
        st.error("Data pasar belum tersedia.")
        return

    # Sorted unique dates
    dates = sorted(prices_df["datetime"].unique())
    if day >= len(dates):
        st.session_state.page = "summary"
        st.rerun()
        return

    current_date = dates[day]
    prices_today = prices_df[prices_df["datetime"] == current_date]

    # ── Top bar ──
    st.markdown(f"### 📅 Hari ke-{day + 1} / {len(dates)} — {pd.Timestamp(current_date).strftime('%d %b %Y')}")

    # Portfolio value calc
    holdings_val = 0.0
    unrealized = 0.0
    for code, h in st.session_state.holdings.items():
        row = prices_today[prices_today["stock_code"] == code]
        if not row.empty:
            cur_price = float(row.iloc[0]["close"])
            holdings_val += cur_price * h["qty"]
            unrealized += (cur_price - h["avg_price"]) * h["qty"]

    total_val = st.session_state.cash + holdings_val
    pnl_pct = ((total_val - st.session_state.initial_cash) / st.session_state.initial_cash) * 100

    # ── KPI row ──
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💰 Cash", fmt_idr(st.session_state.cash))
    k2.metric("📦 Aset", fmt_idr(holdings_val))
    k3.metric("💼 Total Portofolio", fmt_idr(total_val), fmt_pct(pnl_pct))
    k4.metric("📈 P&L Terealisasi", fmt_idr(st.session_state.realized_pnl))

    st.divider()

    # ── Stock tabs ──
    stock_codes = stocks_df["stock_code"].tolist()
    tabs = st.tabs(stock_codes)

    for i, code in enumerate(stock_codes):
        with tabs[i]:
            stock_info = stocks_df[stocks_df["stock_code"] == code].iloc[0]
            stock_prices = prices_df[prices_df["stock_code"] == code].sort_values("datetime")

            # Only show data up to current day
            visible_prices = stock_prices[stock_prices["datetime"] <= current_date]

            if visible_prices.empty:
                st.warning(f"Belum ada data harga untuk {code}")
                continue

            latest = visible_prices.iloc[-1]
            prev_close = float(visible_prices.iloc[-2]["close"]) if len(visible_prices) > 1 else float(latest["open"])
            cur_close = float(latest["close"])
            change_pct = ((cur_close - prev_close) / prev_close * 100) if prev_close else 0

            # Log view telemetry
            log_telemetry(sid, "stock_view", code, {"day": day, "price": cur_close})

            # ── Header ──
            c1, c2, c3 = st.columns([2, 1, 1])
            with c1:
                st.markdown(f"**{code}** — {stock_info['company_name']}")
                st.caption(f"Sektor: {stock_info['sector']}")
            with c2:
                color = "🟢" if change_pct >= 0 else "🔴"
                st.metric("Harga", f"Rp {cur_close:,.0f}", f"{color} {fmt_pct(change_pct)}")
            with c3:
                st.metric("Volume", f"{int(latest['volume']):,}")

            # ── Chart ──
            fig = go.Figure(data=[go.Candlestick(
                x=visible_prices["datetime"],
                open=visible_prices["open"],
                high=visible_prices["high"],
                low=visible_prices["low"],
                close=visible_prices["close"],
                increasing_line_color="#26a69a",
                decreasing_line_color="#ef5350",
            )])
            fig.update_layout(
                height=350,
                margin=dict(l=0, r=0, t=10, b=0),
                xaxis_rangeslider_visible=False,
                yaxis_title="Harga (Rp)",
                template="plotly_dark",
            )
            st.plotly_chart(fig, use_container_width=True)

            # ── Current holdings for this stock ──
            holding = st.session_state.holdings.get(code, {"qty": 0, "avg_price": 0})
            if holding["qty"] > 0:
                h_val = holding["qty"] * cur_close
                h_pnl = (cur_close - holding["avg_price"]) * holding["qty"]
                h_pnl_pct = ((cur_close - holding["avg_price"]) / holding["avg_price"] * 100) if holding["avg_price"] else 0
                st.info(f"📦 Holding: **{holding['qty']:,} lot** @ avg Rp {holding['avg_price']:,.0f} | "
                        f"Nilai: {fmt_idr(h_val)} | P&L: {fmt_idr(h_pnl)} ({fmt_pct(h_pnl_pct)})")

            # ── Trade form ──
            st.markdown("##### 🔄 Transaksi")
            tc1, tc2, tc3 = st.columns(3)
            with tc1:
                action = st.radio("Aksi", ["Beli", "Jual"], key=f"action_{code}", horizontal=True)
            with tc2:
                max_buy = int(st.session_state.cash // cur_close) if cur_close > 0 else 0
                max_sell = holding["qty"]
                max_qty = max_buy if action == "Beli" else max_sell
                qty = st.number_input("Jumlah (lot)", min_value=0, max_value=max(max_qty, 0),
                                      value=0, step=1, key=f"qty_{code}")
            with tc3:
                st.markdown(f"**Harga:** Rp {cur_close:,.0f}")
                if qty > 0:
                    total_cost = qty * cur_close
                    st.markdown(f"**Total:** {fmt_idr(total_cost)}")

            # Decision log
            dc1, dc2 = st.columns(2)
            with dc1:
                confidence = st.slider("Keyakinan (1-10)", 1, 10, 5, key=f"conf_{code}")
            with dc2:
                reason = st.text_input("Alasan singkat", key=f"reason_{code}",
                                       placeholder="Contoh: tren naik, support kuat")

            if st.button(f"{'🟢 Beli' if action == 'Beli' else '🔴 Jual'} {code}",
                         key=f"trade_{code}", use_container_width=True, disabled=(qty == 0)):
                order_type = "BUY" if action == "Beli" else "SELL"
                total = qty * cur_close

                if order_type == "BUY":
                    if total > st.session_state.cash:
                        st.error("Cash tidak cukup!")
                        continue
                    st.session_state.cash -= total
                    old = st.session_state.holdings.get(code, {"qty": 0, "avg_price": 0})
                    new_qty = old["qty"] + qty
                    new_avg = ((old["avg_price"] * old["qty"]) + total) / new_qty if new_qty > 0 else 0
                    st.session_state.holdings[code] = {"qty": new_qty, "avg_price": new_avg}
                else:
                    if qty > holding["qty"]:
                        st.error("Tidak punya cukup saham!")
                        continue
                    st.session_state.cash += total
                    realized = (cur_close - holding["avg_price"]) * qty
                    st.session_state.realized_pnl += realized
                    new_qty = holding["qty"] - qty
                    if new_qty == 0:
                        del st.session_state.holdings[code]
                    else:
                        st.session_state.holdings[code] = {"qty": new_qty, "avg_price": holding["avg_price"]}

                now = datetime.now().isoformat()
                # Save trade order
                with get_db() as conn:
                    conn.execute(
                        """INSERT INTO trade_orders
                           (session_id, stock_code, order_time, order_type, quantity, price, total, status, execution_time)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (sid, code, now, order_type, qty, cur_close, total, "FILLED", now),
                    )

                # Save holdings
                with get_db() as conn:
                    conn.execute("DELETE FROM holdings WHERE session_id=? AND stock_code=?", (sid, code))
                    h = st.session_state.holdings.get(code)
                    if h:
                        conn.execute(
                            "INSERT INTO holdings (session_id, stock_code, quantity, average_price, current_price) VALUES (?,?,?,?,?)",
                            (sid, code, h["qty"], h["avg_price"], cur_close),
                        )

                # Telemetry
                log_telemetry(sid, "trade_executed", code, {
                    "order_type": order_type, "qty": qty, "price": cur_close,
                    "total": total, "day": day, "cash_after": st.session_state.cash,
                })
                log_decision(sid, code, order_type, confidence, reason)

                # Snapshot
                new_holdings_val = sum(
                    float(prices_today[prices_today["stock_code"] == c].iloc[0]["close"]) * h["qty"]
                    for c, h in st.session_state.holdings.items()
                    if not prices_today[prices_today["stock_code"] == c].empty
                )
                save_snapshot(sid, st.session_state.cash, new_holdings_val,
                              st.session_state.realized_pnl, unrealized)

                st.success(f"✅ {order_type} {qty} lot {code} @ Rp {cur_close:,.0f}")
                st.rerun()

    # ── Advance day button ──
    st.divider()
    col_l, col_r = st.columns([3, 1])
    with col_r:
        if st.button("⏭️ Hari Berikutnya", use_container_width=True, type="primary"):
            log_telemetry(sid, "day_advance", payload={"from_day": day, "to_day": day + 1})

            # Snapshot at end of day
            save_snapshot(sid, st.session_state.cash, holdings_val,
                          st.session_state.realized_pnl, unrealized)

            st.session_state.day_index = day + 1
            st.rerun()

    with col_l:
        if st.button("⏹️ Akhiri Simulasi", type="secondary"):
            st.session_state.page = "summary"
            st.rerun()


# ════════════════════════════════════════════════════════════
# PAGE 4: Summary & Post-questionnaire
# ════════════════════════════════════════════════════════════

def page_summary():
    sid = st.session_state.session_id
    st.title("📋 Ringkasan Simulasi")

    # Finalize session
    now = datetime.now().isoformat()
    start = st.session_state.session_start or now
    try:
        duration = int((datetime.fromisoformat(now) - datetime.fromisoformat(start)).total_seconds())
    except Exception:
        duration = 0

    with get_db() as conn:
        conn.execute(
            "UPDATE game_sessions SET end_time=?, total_duration_seconds=?, final_cash=? WHERE session_id=?",
            (now, duration, st.session_state.cash, sid),
        )
    log_telemetry(sid, "session_end", payload={"duration_seconds": duration})

    # ── Results ──
    total_val = st.session_state.cash
    # Add remaining holdings value
    prices_df = load_prices()
    dates = sorted(prices_df["datetime"].unique())
    last_date = dates[min(st.session_state.day_index, len(dates) - 1)]
    prices_last = prices_df[prices_df["datetime"] == last_date]

    holdings_val = 0
    for code, h in st.session_state.holdings.items():
        row = prices_last[prices_last["stock_code"] == code]
        if not row.empty:
            holdings_val += float(row.iloc[0]["close"]) * h["qty"]

    total_val += holdings_val
    pnl = total_val - st.session_state.initial_cash
    pnl_pct = (pnl / st.session_state.initial_cash * 100) if st.session_state.initial_cash else 0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Modal Awal", fmt_idr(st.session_state.initial_cash))
    k2.metric("Nilai Akhir", fmt_idr(total_val), fmt_pct(pnl_pct))
    k3.metric("P&L", fmt_idr(pnl))
    k4.metric("Durasi", f"{duration // 60} menit {duration % 60} detik")

    # Trade history
    with get_db() as conn:
        trades = pd.read_sql(
            "SELECT order_time, stock_code, order_type, quantity, price, total FROM trade_orders WHERE session_id=? ORDER BY order_time",
            conn, params=(sid,),
        )
    if not trades.empty:
        st.subheader("📜 Riwayat Transaksi")
        st.dataframe(trades, use_container_width=True, hide_index=True)

    # Portfolio equity curve
    with get_db() as conn:
        snapshots = pd.read_sql(
            "SELECT snapshot_time, total_value, drawdown FROM portfolio_snapshots WHERE session_id=? ORDER BY snapshot_time",
            conn, params=(sid,),
        )
    if not snapshots.empty:
        st.subheader("📈 Kurva Portofolio")
        snapshots["snapshot_time"] = pd.to_datetime(snapshots["snapshot_time"])
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=snapshots["snapshot_time"], y=snapshots["total_value"],
                                 mode="lines+markers", name="Total Portofolio"))
        fig.update_layout(height=300, template="plotly_dark", yaxis_title="Rp")
        st.plotly_chart(fig, use_container_width=True)

    # ── Post-session questionnaire ──
    st.divider()
    st.subheader("📝 Kuesioner Pasca-Simulasi")
    st.markdown("Bantu kami memahami pengalaman Anda selama simulasi.")

    with st.form("questionnaire"):
        q1 = st.slider("Seberapa berisiko keputusan investasi Anda? (1=Sangat Konservatif, 10=Sangat Agresif)",
                        1, 10, 5)
        q2 = st.slider("Seberapa yakin Anda memahami informasi pasar yang ditampilkan? (1=Tidak Yakin, 10=Sangat Yakin)",
                        1, 10, 5)
        q3 = st.slider("Seberapa emosional Anda saat mengambil keputusan? (1=Sangat Rasional, 10=Sangat Emosional)",
                        1, 10, 5)

        submitted = st.form_submit_button("Kirim & Selesai", use_container_width=True)

    if submitted:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO questionnaires (player_id, risk_score, financial_literacy, emotion_score, created_at) VALUES (?,?,?,?,?)",
                (st.session_state.player_id, q1, q2, q3, now),
            )
        log_telemetry(sid, "questionnaire_submitted", payload={"risk": q1, "literacy": q2, "emotion": q3})
        st.success("✅ Terima kasih! Data Anda telah tersimpan.")
        st.balloons()


# ════════════════════════════════════════════════════════════
# Router
# ════════════════════════════════════════════════════════════

PAGES = {
    "register": page_register,
    "scenario": page_scenario,
    "trading": page_trading,
    "summary": page_summary,
}

# Sidebar
with st.sidebar:
    st.image("https://stockbit.com/assets/stockbit-logo.png", width=150)
    st.markdown("---")
    if st.session_state.username:
        st.markdown(f"👤 **{st.session_state.username}**")
    st.caption(f"Page: {st.session_state.page}")
    if st.session_state.page == "trading":
        st.caption(f"Day: {st.session_state.day_index + 1}")

PAGES[st.session_state.page]()
