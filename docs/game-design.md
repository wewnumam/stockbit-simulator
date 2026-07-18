# Game Design Document

**Stockbit Trading Simulator**

| Field | Value |
|---|---|
| Version | 1.0 |
| Platform | Web (Streamlit) |
| Type | Research simulation / serious game |
| Language | Indonesian UI, English data |
| Target Users | Indonesian retail investors (research participants) |

---

## 1. Overview

Simulasi perdagangan saham berbasis web untuk penelitian perilaku investor ritel Indonesia. Peserta berdagang saham-saham IDX dalam 3 skenario pasar berbeda, sementara sistem mencatat setiap interaksi untuk analisis perilaku.

**Tujuan penelitian:** Mengumpulkan data perilaku trading riil — termasuk pola keputusan, manajemen risiko, dan emosi — dalam kondisi pasar tervariasi.

---

## 2. Core Game Loop

```mermaid
flowchart TD
    A[Registrasi<br/>identitas + demografi] --> B[Pilih Skenario<br/>bull / bear / sideways]
    B --> C{Hari ke-N<br/>N ≤ 60}
    C -->|lihat harga| D[Analisis Saham<br/>chart + info]
    D --> E{Keputusan?}
    E -->|beli/jual| F[Esekusi Trade<br/>lot × harga close]
    E -->|skip| G[Hari Berikutnya]
    F --> G
    G --> H{Hari ≤ 60?}
    H -->|ya| C
    H -->|tidak /akhiri| I[Ringkasan<br/>P&L + kurva]
    I --> J[Kuesioner<br/>risiko + emosi]
    J --> K[Selesai ✅]
```

---

## 3. Session Flow

```mermaid
sequenceDiagram
    participant P as Peserta
    participant A as Aplikasi
    participant DB as Database

    P->>A: Isi form registrasi
    A->>DB: INSERT players
    P->>A: Pilih skenario
    A->>DB: INSERT game_sessions
    loop 60 hari simulasi
        P->>A: Lihat tab saham
        A->>DB: INSERT telemetry (stock_view)
        P->>A: Input beli/jual + confidence + alasan
        A->>DB: INSERT trade_orders
        A->>DB: INSERT decision_logs
        A->>DB: UPDATE holdings
        A->>DB: INSERT portfolio_snapshots
        P->>A: Klik "Hari Berikutnya"
        A->>DB: INSERT portfolio_snapshots (end-of-day)
    end
    P->>A: Klik "Akhiri Simulasi"
    A->>DB: UPDATE game_sessions
    P->>A: Isi kuesioner
    A->>DB: INSERT questionnaires
```

---

## 4. Game States

```mermaid
stateDiagram-v2
    [*] --> Register
    Register --> Scenario
    Scenario --> Trading
    Trading --> Trading : Hari Berikutnya
    Trading --> Summary : Akhiri / hari ke-60
    Summary --> [*]
```

| State | Trigger | Aksi |
|---|---|---|
| Register | Buka app | Form demografi → simpan player |
| Scenario | Submit registrasi | Pilih market context |
| Trading | Pilih skenario | Simulasi 60 hari, trading bebas |
| Summary | Akhiri / max hari | Tampilkan hasil + kuesioner |

---

## 5. Trading Mechanics

### 5.1 Modal

| Parameter | Nilai |
|---|---|
| Modal awal | Rp 100.000.000 (100 juta) |
| Satuan perdagangan | 1 lot |
| Harga eksekusi | Close price hari ini |
| Order type | Market order (instant fill) |
| Slippage | Tidak ada |
| Fee komisi | Tidak ada |

### 5.2 Membeli

```
cash -= qty × close_price
avg_price = (old_avg × old_qty + total) / new_qty
holdings[code] = {qty: new_qty, avg_price}
```

### 5.3 Menjual

```
cash += qty × close_price
realized_pnl += (close_price - avg_price) × qty
new_qty = old_qty - qty
```

Jika `new_qty = 0`, holdings dihapus.

### 5.4 Constraints

| Constraint | Logic |
|---|---|
| Beli | `qty × price ≤ cash` |
| Jual | `qty ≤ holdings[code].qty` |
| Input qty | `0 ≤ qty ≤ max(cash/price, holdings)` |

---

## 6. Stocks

| Code | Nama | Sektor | Harga Awal | Volume Dasar |
|---|---|---|---|---|
| BBCA | Bank Central Asia | Banking | Rp 9.200 | 15.000.000 |
| TLKM | Telkom Indonesia | Telecom | Rp 3.600 | 25.000.000 |
| ASII | Astra International | Automotive | Rp 5.200 | 12.000.000 |
| UNVR | Unilever Indonesia | Consumer Goods | Rp 3.400 | 8.000.000 |
| BBRI | Bank Rakyat Indonesia | Banking | Rp 5.700 | 20.000.000 |

Semua saham bersifat **fiktif** — harga dihasilkan secara sintetis.

---

## 7. Market Scenarios

| Skenario | Tipe | Deskripsi | Drift | Volatility |
|---|---|---|---|---|
| Bull Market Rally | `bull` | Tren naik berkelanjutan, kepercayaan investor meningkat | +0.08%/hari | 1.5% |
| Bear Market Crash | `bear` | Penurunan tajam, capital outflow, rupiah melemah | +0.08%/hari | 1.5% |
| Sideways Consolidation | `sideways` | Rentang sempit, no clear trend | +0.08%/hari | 1.5% |

> **Catatan:** Saat ini drift dan volatility identik untuk semua skenario. Variasi hanya pada **konteks naratif** yang ditampilkan ke peserta. Perbedaan harga aktual antar skenario dihasilkan dari seed random yang berbeda.

### Price Generation

```
daily_return = drift + volatility × N(0,1)
close = prev_close × (1 + daily_return)
open = prev_close × (1 + N(0, 0.005))
high = max(open, close) + |N(0, 0.5%)|
low  = min(open, close) - |N(0, 0.5%)|
volume = base × (0.5 + random())
```

Seed: `random.seed(42)` → hasil deterministik, reproducible.

---

## 8. Data Collection (Research Telemetry)

### 8.1 Event Types

```mermaid
flowchart LR
    subgraph User Actions
        A[Register] --> B[Start Session]
        B --> C[View Stock Tab]
        C --> D[Execute Trade]
        D --> E[Advance Day]
        E --> F[End Session]
        F --> G[Submit Questionnaire]
    end

    subgraph Logged Events
        B --> |session_start| T1[telemetry_events]
        C --> |stock_view| T2[telemetry_events]
        D --> |trade_executed| T3[telemetry_events]
        E --> |day_advance| T4[telemetry_events]
        F --> |session_end| T5[telemetry_events]
        G --> |questionnaire_submitted| T6[telemetry_events]
    end
```

### 8.2 Collected Metrics

| Metric | Source | Research Purpose |
|---|---|---|
| Usia, gender, pendidikan | Registrasi | Profil demografis |
| Pengalaman investasi | Registrasi | baseline skill |
| Risk profile (self-assessed) | Registrasi | Dikorelasikan dengan perilaku aktual |
| Pilihan skenario | Scenario page | Preferensi risk-seeking |
| Stock view sequence | Tab navigation | Attention allocation |
| Trade direction + size | Trading page | Position sizing behavior |
| Confidence score (1-10) | Per-trade slider | Overconfidence measurement |
| Free-text reason | Per-trade input | Reasoning quality |
| Portfolio snapshots | Every trade + day-end | Risk management patterns |
| Drawdown | Calculated per snapshot | Loss aversion indicators |
| Session duration | Calculated | Engagement / rushing |
| Post-risk score (1-10) | Kuesioner | Self-perception vs. actual |
| Financial literacy (1-10) | Kuesioner | Knowledge correlation |
| Emotion score (1-10) | Kuesioner | Emotional trading correlation |

### 8.3 Portfolio Tracking

```mermaid
flowchart TD
    A[Trade executed] --> B[Save trade_orders]
    A --> C[Update holdings]
    A --> D[Calculate unrealized P&L]
    A --> E[Calculate drawdown from peak]
    A --> F[INSERT portfolio_snapshots]
    
    G[Day advance] --> H[End-of-day snapshot]
    H --> F
```

---

## 9. UI Layout

### 9.1 Trading Page (Main Screen)

```mermaid
flowchart TD
    subgraph TopBar["Top Bar"]
        T1["📅 Hari ke-N / 60 — DD MMM YYYY"]
    end

    subgraph KPI["KPI Row"]
        K1["💰 Cash"] --- K2["📦 Aset"] --- K3["💼 Total Portofolio + P&L%"] --- K4["📈 P&L Terealisasi"]
    end

    subgraph Tabs["Stock Tabs (per saham)"]
        subgraph Tab["Tab: BBCA"]
            H["Header: nama, sektor, harga, change%, volume"]
            C["Candlestick Chart (Plotly, dark theme)"]
            I["Info holding saat ini (jika ada)"]
            F["Form: Beli/Jual + lot + confidence + alasan"]
        end
    end

    subgraph Bottom["Bottom Controls"]
        B1["⏭️ Hari Berikutnya"] --- B2["⏹️ Akhiri Simulasi"]
    end

    TopBar --> KPI --> Tabs --> Bottom
```

### 9.2 Visual Style

| Element | Style |
|---|---|
| Theme | `plotly_dark` |
| Chart type | Candlestick (OHLC) |
| Chart height | 350px |
| Layout | `wide` (full-width) |
| Green | `#26a69a` |
| Red | `#ef5350` |
| Currency format | `Rp X.XXX jt` / `Rp X,B` |
| Sidebar | Logo + username + page info |

---

## 10. Post-Session Questionnaire

| # | Pertanyaan | Skala | Label |
|---|---|---|---|
| Q1 | Seberapa berisiko keputusan investasi Anda? | 1–10 | 1=Sangat Konservatif, 10=Sangat Agresif |
| Q2 | Seberapa yakin Anda memahami informasi pasar? | 1–10 | 1=Tidak Yakin, 10=Sangat Yakin |
| Q3 | Seberapa emosional Anda saat mengambil keputusan? | 1–10 | 1=Sangat Rasional, 10=Sangat Emosional |

---

## 11. Database Schema

Lihat [schema.md](schema.md) untuk referensi lengkap 10 tabel.

### Key Relationships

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
    stocks ||--o{ market_prices : prices
```

---

## 12. Scope & Limitations

### In Scope
- ✅ 5 saham IDX fiktif
- ✅ 3 skenario pasar (naratif)
- ✅ Trading beli/jual tanpa komisi
- ✅ Portfolio tracking + drawdown
- ✅ Telemetry lengkap untuk penelitian
- ✅ Kuesioner pasca-simulasi

### Out of Scope
- ❌ Order book / limit order / stop loss
- ❌ Komisi broker, pajak, slippage
- ❌ Data pasar real-time
- ❌ Multiplayer / leaderboard
- ❌ User authentication (login)
- ❌ Short selling
- ❌ Margin trading
- ❌ Analitik real-time / backtesting

### Known Limitations
1. **Drift & volatility identik** antar skenario — variasi hanya naratif
2. **Seed fixed (42)** — semua peserta melihat data harga yang sama
3. **Tidak ada reset** — refresh browser kehilangan session state
4. **Single-user** — tidak ada concurrent session handling
5. **SQLite** — tidak cocok untuk deployment multi-user production

---

## 13. Future Improvements

| Prioritas | Fitur | Alasan |
|---|---|---|
| P0 | Seed berbeda per skenario | Agar harga bervariasi antar skenario |
| P0 | Session persistence | Survive browser refresh |
| P1 | Komisi broker realistis | Mempengaruhi profitabilitas |
| P1 | Data harga dari Yahoo Finance / IDX API | Realisme |
| P2 | Leaderboard anonymized | Engagement peserta |
| P2 | Export CSV/analytics dashboard | Analisis peneliti |
| P3 | Multiplayer / auction | Social dynamics |
| P3 | Admin panel untuk manage peserta | Researcher workflow |
