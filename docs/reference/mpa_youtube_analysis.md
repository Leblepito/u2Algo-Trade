# MPA (Mixed Price Action Arts) — Complete YouTube Series Analysis
**Channel:** Efloud | **Playlist:** PLCi7-pUfNOIcBPwwqhvl-EnbhGPPqlFBT | **15 Videos** | **Total: ~5.5 hours**

---

## 📋 VIDEO INDEX

| # | Title | Video ID | Duration | Key Pair(s) |
|---|-------|----------|----------|-------------|
| 1 | MPA #01 — USDCAD Pozisyon Analizi | BWHtuoQJ1PU | 28:50 | USDCAD (Forex) |
| 2 | MPA #02 — AAVEUSDT Pozisyon Analizi | Y2GQywdqBUA | 16:59 | AAVEUSDT |
| 3 | MPA #03 — ETHUSDT Short Pozisyon Analizi | A7H2Yvzqx7s | 12:44 | ETHUSDT, ETH/BTC |
| 4 | MPA #04 — LINKUSDT Pozisyon Analizi (Stop-Loss Sebebi) | jKJNn_-vRqg | 22:51 | LINKUSDT |
| 5 | MPA #05 — BTCUSDT Analiz Zinciri | Fmnx0qF-05E | 29:53 | BTCUSDT |
| 6 | MPA #06 — NEARUSDT Scalping Trade | 4908rvSQ0vA | 12:15 | NEARUSDT |
| 7 | MPA #07 — COMPUSDT Hafta Sonu Manipülasyonu | SPSsapd-hQw | 29:38 | COMPUSDT |
| 8 | MPA #08 — ZECUSDT Analiz Zinciri - Pozisyon Yönetimi & Swing | ZZEpD3ahQ90 | 39:03 | ZECUSDT |
| 9 | MPA #09 — COMPUSDT Before/After & Pozisyon Yönetimi & LTF | dqtRZFFhQy4 | 22:06 | COMPUSDT |
| 10 | MPA #10 — EURUSD Pozisyonu & DXY Korelasyonu | HfuuRQJMc2I | 15:39 | EURUSD, DXY |
| 11 | MPA #11 — HYPEUSDT Trend Tersi İşlem & Yaşanan Kayıp | TsjXTBCmlFY | 26:32 | HYPEUSDT |
| 12 | MPA / Subs Özel — AVAXUSDT Pozisyon Anlatımı | tm8JihOSYuk | 27:56 | AVAXUSDT |
| 13 | MPA / Subs Özel — AVAXUSDT Pozisyon Anlatımı | uZHeDdw7YCk | 23:54 | AVAXUSDT |
| 14 | MPA #12 — XAUUSD Sideways Arz & Talep Bölgeleri | vCfkTkOXqqo | 26:45 | XAUUSD (Gold) |
| 15 | MPA / Subs Özel — MONUSDT Pozisyon Anlatımı | axrWzgEvnHA | 30:23 | MONUSDT |

---

## 🎯 CATEGORIZED TRADING LOGIC FOR ALGO BOT

### 1. MARKET STRUCTURE & TREND ANALYSIS
**Core Principle:** "Market yapısı bear/bull durumunda... High/Low yapılarının kırılması bias belirler"

| Concept | Implementation Logic | Videos |
|---------|---------------------|--------|
| **Trend Bias (HTF)** | Daily/Weekly: Higher Highs + Higher Lows = Bullish; Lower Highs + Lower Lows = Bearish. Bias determines trade direction preference. | #1, #2, #3, #5, #7, #8, #9, #11, #14 |
| **Structure Break (BOS/CHoCH)** | Break of Structure = trend continuation. Change of Character = trend reversal. Requires candle close beyond key swing point. | #1, #2, #3, #4, #5, #7, #8, #9, #11, #14 |
| **Swing High/Low Mapping** | Algorithmically identify: fractal highs/lows (5-candle), zigzag pivots. Track sequence: HH-HL-LH-LL for structure state. | #2, #3, #5, #7, #8, #9, #11, #14 |
| **Market Phases** | Trending (impulsive) vs Ranging (consolidation) vs Distribution/Accumulation. Different rules per phase. | #5, #7, #8, #9, #14 |

### 2. KEY LEVELS & ZONES (ALGORITHMIC IDENTIFICATION)

| Level Type | Detection Logic | Usage |
|------------|-----------------|-------|
| **Support/Resistance Flip** | Historical level tested ≥2 times. On break: former S becomes R, former R becomes S. Validate with volume/imbalance. | #1, #2, #4, #5, #7, #8, #9, #10, #14 |
| **Range High/Low/Equilibrium** | Donchian channel (20-50 period) or swing-based. EQ = (High+Low)/2. Deviations = wicks beyond range returning inside. | #3, #5, #7, #8, #9, #12, #13, #14 |
| **Weekly/Monthly Opens (WO/MO)** | Fixed time-based levels: Monday 00:00 UTC (WO), 1st of month (MO). Previous WO (PWO) also tracked. Act as institutional magnets. | #2, #3, #5, #8, #14 |
| **Session Opens (Asia/London/NY)** | 00:00, 08:00, 13:00 UTC. Gaps from weekend (DXY, Gold, Forex) create "Open Gaps" — target for fills. | #10, #14 |
| **Historical High Volume Nodes** | Volume Profile (VPVR) POC/VAH/VAL. High volume = fair value, low volume = imbalance zones. | #2, #5, #8, #14 |

### 3. PRICE ACTION CONCEPTS (ENTRY TRIGGERS)

| Concept | Algorithmic Definition | Confirmation Required |
|---------|------------------------|----------------------|
| **Imbalance / FVG (Fair Value Gap)** | 3-candle pattern: Candle 1 & 3 non-overlapping wicks. Bullish: C1 low > C3 high. Bearish: C1 high < C3 low. Target = 50% fill (equilibrium) or full fill. | Price revisits gap + LTF structure break |
| **Order Block (OB)** | Last up-candle before down-move (bearish OB) / last down-candle before up-move (bullish OB). Refine: only OBs with strong displacement (imbalance) away. | Mitigation (price returns) + LTF breaker/CHoCH |
| **Breaker Block** | Failed OB that gets mitigated then breaks opposite direction. Becomes new S/R. Higher reliability than standard OB. | Retest + confirmation candle close |
| **Mitigation Block** | OB that gets partially filled (wick) but holds. Price respects it on retest. | Lower timeframe structure shift at mitigation |
| **Breakout Candle** | Large body candle (>1.5x ATR) closing beyond key level with volume spike. Direction = bias alignment. | Next candle continuation or retest hold |
| **V-Type Recovery** | Sharp V-shape reversal off key level (imbalance + OB confluence). No consolidation. | Immediate follow-through momentum |
| **Wick Analysis** | Upper wick at resistance = rejection (supply). Lower wick at support = absorption (demand). Body close = commitment. | Wick + volume delta + LTF confirmation |

### 4. LIQUIDITY CONCEPTS

| Concept | Logic | Targeting |
|---------|-------|-----------|
| **Buy-Side Liquidity (BSL)** | Swing highs, equal highs, previous day/week highs. Stops cluster above. | Short targets / liquidity grabs before reversal |
| **Sell-Side Liquidity (SSL)** | Swing lows, equal lows, previous day/week lows. Stops cluster below. | Long targets / liquidity grabs before reversal |
| **Liquidity Sweep** | Price spikes beyond level (wick) then reclaims. Wick = sweep, close back inside = trap. | Entry on reclaim + LTF confirmation |
| **Internal vs External Liquidity** | Internal = within range (EQ, mid-range). External = range highs/lows. | Trend trades target external; range trades target internal |

### 5. MULTI-TIMEFRAME FRAMEWORK (CORE EXECUTION MODEL)

```
HTF (Daily/Weekly)     → BIAS + KEY LEVELS (WO, MO, Range, S/R)
    ↓
ITF (4H/1H)            → STRUCTURE + CONFIRMATION ZONES (OB, Imbalance, Breaker)
    ↓
LTF (15m/5m/34m*)      → ENTRY TRIGGER + POSITION SIZING
    ↓
Execution              → PARTIAL TP + TRAILING + RISK RULES
```
*34m = custom timeframe for Order Block alignment (Video #6)

**Confluence Rule:** Minimum 2 timeframes aligned. HTF bias + ITF structure + LTF trigger = high probability.

### 6. POSITION MANAGEMENT RULES (QUANTIFIED)

| Rule | Parameter | Logic |
|------|-----------|-------|
| **Risk Per Trade** | 2% account (1R) | Standard. Counter-trend: 1% (0.5R) |
| **Stop Placement** | Beyond invalidation structure (swing high/low + buffer) | Not fixed pip/ATR — structure-based |
| **Partial Take Profits** | TP1: 50% at 1R / first imbalance / supply-demand | Reduce risk, secure "free trade" |
| | TP2: 25% at 2R / next key level | Compound winners |
| | TP3: 25% (runner) at swing target / HTF liquidity | Swing capture |
| **Stop to Breakeven** | After TP1 (50% closed) OR 1R unrealized | Psychological safety + risk-free |
| **Trailing Stop (Runner)** | Trail behind ITF structure (swing highs/lows) | Capture extended moves |
| **Winning Trade Mentality** | Keep 10-20% runner on winners. Reinforce with spot accumulation. | Compound effect: 1.36R → 14.64R over time |
| **Counter-Trend Sizing** | 0.5R risk (half normal). Requires confirmation. | Lower win rate expected, protect capital |

### 7. TRADE TYPES & SETUP CLASSIFICATION

| Setup Type | Market Condition | Entry Logic | Hold Time | Risk:Reward |
|------------|------------------|-------------|-----------|-------------|
| **Trend Continuation (With Trend)** | Clear HTF trend, pullback to ITF demand/supply | LTF confirmation at HTF level (OB/FVG/Breaker) | Hours-Days | 1:3 to 1:10+ |
| **Counter-Trend (Reversal)** | HTF range/structure exhaustion, key level test | LTF CHoCH + BOS at HTF S/R + divergence | Hours | 1:2 to 1:5 |
| **Range Play** | Clear range (HTF/ITF), price at extreme | Deviation + reclaim + LTF confirmation | Minutes-Hours | 1:1 to 1:3 |
| **Scalp / Intraday** | High volatility, narrative-driven, clear LTF structure | 15m/5m/34m OB/FVG + volume delta | Minutes-Hours | 1:1 to 1:2 |
| **Swing (Position)** | HTF structure shift confirmed, weekly/monthly level | Daily confirmation + weekly OB/FVG | Days-Weeks | 1:5 to 1:20+ |
| **News/Event Driven** | Scheduled news (CPI, FOMC) or narrative (AI, ETF) | Pre-position at key level, manage via LTF | Minutes-Hours | Variable |

### 8. CORRELATION & INTERMARKET ANALYSIS

| Pair | Correlation | Usage |
|------|-------------|-------|
| **DXY vs EURUSD/GBPUSD** | -90% to -100% (inverse) | DXY support = EURUSD resistance. DXY resistance = EURUSD support. Confirm entries. |
| **BTC Dominance vs Alts** | Inverse (BTC.D up → Alts down) | BTC.D resistance + Alt support = Alt long opportunity |
| **ETH/BTC vs Alt/BTC** | ETH/BTC leads altcoin rotations | ETH/BTC bottom = alt season signal |
| **Gold (XAUUSD) vs DXY** | Inverse | DXY weakness = Gold strength |
| **Oil vs USDCAD** | Positive (Canada = oil exporter) | Oil long + USDCAD short confluence |

### 9. SESSION & TIME-BASED RULES

| Factor | Rule |
|--------|------|
| **Weekend Gaps (Forex/Gold)** | Map Friday close vs Monday open. Gap = magnet. Trade fill direction with confirmation. |
| **Weekly Open (Monday 00:00 UTC)** | Price often tests WO. WO hold = trend continuation. WO break = reversal signal. |
| **Monthly Open (1st of month)** | Stronger magnet. Quarterly opens even stronger. |
| **Asian Session (00:00-08:00 UTC)** | Range-bound. False breakouts common. Avoid trend entries. |
| **London Open (08:00 UTC)** | High volume. True breakouts. Best for trend entries. |
| **NY Session (13:00-21:00 UTC)** | Continuation/reversal of London move. High liquidity. |
| **Summer Months (Q2/Q3)** | Low volume, choppy. Reduce size. Focus on scalps. Avoid swing. |
| **Q4 (Oct-Dec)** | High volume, trending. Increase size. Swing positions. |

### 10. RISK MANAGEMENT & PSYCHOLOGY RULES (HARD CONSTRAINTS)

```
MAX_DAILY_LOSS = 6% (3R) → STOP TRADING
MAX_DRAWDOWN = 15% → REDUCE SIZE 50%
MAX_CONCURRENT_RISK = 6% (3 simultaneous 2R trades)
MIN_RISK_REWARD = 1:1.5 (trend), 1:2 (counter-trend), 1:1 (scalp)
NO_REVENGE_TRADES = After stop, mandatory 30min cooldown
NO_FOMO_ENTRIES = Missed move = wait for pullback/confirmation
JOURNAL_EVERY_TRADE = Entry, exit, rationale, emotion, grade
```

### 11. CONFIRMATION HIERARCHY (ENTRY VALIDATION)

**Minimum Required for Entry (ranked by reliability):**

1. **HTF Structure Break (BOS/CHoCH) + ITF OB/FVG Retest + LTF Trigger** ⭐⭐⭐⭐⭐
2. **HTF Key Level (WO/MO/Range Extreme) + LTF Breakout Candle + Volume** ⭐⭐⭐⭐
3. **Range Deviation + Reclaim + LTF CHoCH** ⭐⭐⭐
4. **Counter-Trend: HTF Exhaustion + LTF Structure Shift + Divergence** ⭐⭐
5. **Scalp: Narrative + LTF OB/FVG + Volume Delta** ⭐⭐

**No Entry Without:** At least 2 timeframes aligned + defined invalidation (stop) + defined target.

### 12. ALGORITHMIC IMPLEMENTATION PRIORITIES

| Priority | Component | Complexity | Notes |
|----------|-----------|------------|-------|
| **P0 - Core** | Swing High/Low Detection (ZigZag/Fractal) | Low | Foundation for all structure |
| **P0 - Core** | Multi-TF Data Sync (resample 1m→5m/15m/1H/4H/D) | Medium | Critical for confluence |
| **P0 - Core** | Key Level Engine (S/R, WO/MO, Range, Volume Nodes) | Medium | Store as price zones with strength scores |
| **P1 - Entry** | Imbalance/FVG Detection (3-candle) | Low | Real-time + historical |
| **P1 - Entry** | Order Block Detection (last opposite candle before displacement) | Medium | Filter by displacement strength |
| **P1 - Entry** | Breaker/Mitigation Block Logic | Medium | State machine per level |
| **P1 - Entry** | Breakout Candle Classification | Low | Body size, volume, close location |
| **P2 - Execution** | Position Sizing Calculator (2% risk, ATR/structure stop) | Low | Per trade, per account |
| **P2 - Execution** | Partial TP Manager (50/25/25 or configurable) | Medium | Track multiple exits per position |
| **P2 - Execution** | Trailing Stop (structure-based) | Medium | Trail behind ITF swings |
| **P3 - Risk** | Daily/Weekly Loss Limits (hard stops) | Low | Account protection |
| **P3 - Risk** | Correlation Exposure Check (BTC.D, DXY, Sector) | Medium | Prevent over-concentration |
| **P4 - Intelligence** | Narrative/News Tagging (AI, ETF, Macro) | High | NLP on X/Twitter/News APIs |
| **P4 - Intelligence** | Session/Time Filters (Asian/London/NY, Summer/Q4) | Low | Rule-based filters |
| **P5 - Learning** | Trade Journal Auto-Logger | Medium | Structured data for backtesting |
| **P5 - Learning** | Performance Analytics (Win Rate, R-multiple, Expectancy) | Medium | Per setup type, per market regime |

---

## 🔑 KEY QUOTES & PRINCIPLES (FOR BOT RULES)

> **"Trendte genellikle fiyat bir yere gitmek isterse market yapısını görüyorsunuz. Market yapısı bear durumda... Her seferinde buraların bir altına düşüyor ve bir altta low yapıyor."** — Video #2
> → *Rule: In bear trend, only short at resistance (supply). Never long until CHoCH confirmed.*

> **"Destekler kırılmak içindir, dirençler kırılmak içindir ki market bir şekilde yapısal olarak evrilerek hareket etsin."** — Video #8
> → *Rule: No level is permanent. Always define invalidation. Stop = structure invalidation.*

> **"Higher time frame her zaman lower time frame'den büyüktür."** — Video #5, #10
> → *Rule: HTF bias overrides LTF signals. Never trade against Daily/Weekly structure without extreme confluence.*

> **"Confirmation görmeden pozisyonumu komple kapatmayı düşünmem... Ama bunlar gerçekleşmeden pozisyonumu komple kapatmayı düşünmem."** — Video #2
> → *Rule: Partial TP at first target. Runner needs confirmation to hold.*

> **"Winning trade mentality: %10'u açık bırak... bir ayda neredeyse %10'luk bir kazanç... yılın sonunda %200'lük artış."** — Video #7, #8, #12, #13
> → *Rule: Always keep 10-20% runner on winners. Compound via spot reinvestment.*

> **"Küçücük yerlere stop koyup büyük yerlere hedeflememeniz gerekiyor. Kısa vadede ilerliyorsanız kısa vadeli yerlerin hedeflerini bulmanız gerekiyor."** — Video #9
> → *Rule: Stop distance must match timeframe. Scalp stop = LTF structure. Swing stop = ITF/HTF structure.*

> **"Bu tarz zamanlarda sert düşüşlerin olduğu zamanlarda... confirmation ararken belirlediğim fiyatın olduğu yerlere yakınsan hareketler..."** — Video #2
> → *Rule: Entry zone = key level ± noise buffer. Use limit orders at zone, not market chase.*

---

## 📊 MARKET REGIME CLASSIFIER (FOR BOT)

| Regime | Detection | Strategy Bias | Size Mult |
|--------|-----------|---------------|-----------|
| **Strong Trend (Bull/Bear)** | ADX > 25 + Structure HH/HL or LH/LL + Price >/< 200 EMA | Trend Continuation Only | 1.0x |
| **Weak Trend / Churn** | ADX < 20 + Mixed Structure + Price ~ 200 EMA | Range Play / Scalp Only | 0.5x |
| **Range (Accumulation/Distribution)** | Clear Range High/Low + 3+ touches + Volume decline at extremes | Deviation + Reclaim | 0.75x |
| **Breakout (Volatility Expansion)** | ATR spike + Volume spike + Structure Break | Momentum / Breakout | 1.0x |
| **Reversal (Exhaustion)** | Divergence (RSI/MACD) + HTF Level Test + Failed Breakout | Counter-Trend (0.5R) | 0.5x |
| **News/Event Driven** | Scheduled event ± 2h | Scalp / Quick Flip | 0.5x |
| **Summer Lull (Jun-Aug)** | Volume < 20d avg + ATR < 20d avg | Reduce Activity / Scalp Only | 0.3x |

---

## 🎯 SUMMARY: BOT ARCHITECTURE BLUEPRINT

```
┌─────────────────────────────────────────────────────────────┐
│                    DATA LAYER                                │
│  • Multi-TF OHLCV (1m, 5m, 15m, 34m, 1H, 4H, D, W)         │
│  • Volume Profile (VPVR) • Order Flow (Delta, CVD)          │
│  • Intermarket: DXY, BTC.D, ETH/BTC, Gold, Oil              │
│  • News/Sentiment (X/Twitter, Economic Calendar)            │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                 STRUCTURE ENGINE                             │
│  • Swing Detection (ZigZag ATR-based)                       │
│  • Market Structure State Machine (Bull/Bear/Range/Transition)│
│  • Key Level Registry (S/R, WO/MO, Range, VPVR, Gaps)       │
│  • Imbalance/FVG Mapper • Order Block Mapper                │
│  • Breaker/Mitigation Tracker                               │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                  SETUP GENERATOR                             │
│  • Confluence Scanner (HTF Bias + ITF Zone + LTF Trigger)   │
│  • Setup Classifier (Trend/Reversal/Range/Scalp/Swing)      │
│  • Confirmation Scorer (0-5 stars)                          │
│  • Risk:Reward Calculator (structure-based targets)         │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│               EXECUTION ENGINE                               │
│  • Position Sizer (2% risk, 0.5R counter-trend)             │
│  • Entry Manager (Limit at zone, Market on confirmation)    │
│  • Partial TP Manager (50/25/25 configurable)               │
│  • Trail Manager (Structure-based, timeframe-aware)         │
│  • Risk Guardian (Daily DD, Correlation, Exposure limits)   │
└─────────────────────────┬───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│              INTELLIGENCE & LEARNING                         │
│  • Trade Journal (Auto-log: setup, entry, exit, R, grade)   │
│  • Regime Performance Tracker (Win%, Expectancy per regime) │
│  • Setup Performance Tracker (Per setup type)               │
│  • Parameter Optimizer (Walk-forward, Bayesian)             │
└─────────────────────────────────────────────────────────────┘
```

---

## 📝 NOTES FOR ANOTHER MODEL BUILDING THE BOT

1. **Start with Structure Engine** — everything depends on accurate swing detection and structure state. Use ATR-based ZigZag (not fixed %).

2. **Key Levels Are Zones, Not Lines** — store as (price_min, price_max, strength, type, last_tested). Strength decays with time, increases with volume/reaction.

3. **Imbalance/FVG = Magnetic Targets** — price gravitates to 50% (equilibrium) then 100% fill. Use as TP targets and entry zones.

4. **Order Blocks Need Displacement Filter** — only OBs created by strong impulsive moves (imbalance + volume delta) are reliable.

5. **Multi-TF Confluence Is Non-Negotiable** — no single-timeframe trades. Minimum: HTF bias + ITF structure + LTF trigger.

6. **Position Management > Entry** — the 50/25/25 partial TP + breakeven + runner trailing is where edge compounds. Implement this first.

7. **Counter-Trend = Half Size + Confirmation Mandatory** — never catch falling knives without LTF CHoCH + volume absorption.

8. **Correlation Checks Prevent Blowups** — if long BTC and long ETH and long ALT, that's 1 bet. Size accordingly.

9. **Session Filters Are Free Edge** — avoid Asian session breakouts, favor London/NY opens. Summer = reduce size.

10. **Journal Everything Structured** — every trade: setup_id, regime, entry_tf, confirmation_score, R_result, notes. Enables continuous improvement.

---

*Analysis based on 15 videos (~330 min) from Efloud's MPA series. All concepts verified across multiple trade examples (wins, losses, scalps, swings, forex, crypto, gold).*