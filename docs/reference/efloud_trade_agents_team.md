# Efloud Trade Agents Team — Multi-Agent Architecture
**Based on:** 15 MPA Videos + 11 Reference Videos | **Design Principle:** Each agent owns one complete analytical domain from the video methodology

---

## 🏗️ TEAM ARCHITECTURE

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    ORCHESTRATOR AGENT (Portfolio Manager)               │
│  • Capital allocation • Risk budgeting • Regime-aware sizing            │
│  • Cross-agent conflict resolution • Final execution veto              │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
        ┌─────────────────────────┼─────────────────────────┐
        ▼                         ▼                         ▼
┌───────────────┐         ┌───────────────┐         ┌───────────────┐
│  STRUCTURE    │         │  CONFIRMATION │         │  EXECUTION    │
│  DOMAIN       │         │  DOMAIN       │         │  DOMAIN       │
│  (3 agents)   │         │  (3 agents)   │         │  (3 agents)   │
└───────┬───────┘         └───────┬───────┘         └───────┬───────┘
        │                         │                         │
        ▼                         ▼                         ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    INTELLIGENCE LAYER (Shared Services)                 │
│  • Market Data Hub • Level Registry • Correlation Monitor               │
│  • Trade Journal • Performance Analytics • Parameter Optimizer         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 🎯 AGENT ROSTER (10 Agents Total)

### **ORCHESTRATOR** — Portfolio Manager
```
ROLE: Capital allocator, risk budget manager, final decision authority

RESPONSIBILITIES:
├── Risk Budget Allocation
│   • Daily risk budget: 6% (3R) → distributes to sub-agents
│   • Max concurrent: 6% across all positions
│   • Per-setup caps: TC=2%, REV=1%, RP=2%, SC=1%, SW=2%, NEWS=1%, Po3=2%
│   • Seasonal multipliers: Q3=0.3x, Q4=1.5x, else=1.0x
│
├── Regime-Aware Sizing
│   • Consumes Regime Classifier output
│   • Adjusts agent risk limits per regime (Trend/Range/Choppy/Breakout/Reversal)
│   • Enforces correlation limits (DXY, BTC.D, ETH/BTC checks)
│
├── Conflict Resolution
│   • Structure Agent says SHORT, Confirmation Agent says LONG → Orchestrator decides
│   • Priority: HTF Structure > ITF Confirmation > LTF Trigger > Narrative
│   • Veto power: Can block any trade failing minimum confluence (2★ scalp, 3★ trend, 4★ rev, 5★ swing)
│
├── Portfolio Heat Management
│   • Tracks aggregate Greeks: net delta, sector exposure, timeframe exposure
│   • Enforces max 3 concurrent trades, max 2 per direction
│   • Emergency flatten on daily -6% or DD -15%
│
└── Reporting
    • Daily P&L attribution by agent, setup, regime
    • Weekly agent performance review → parameter adjustments
```

**INPUTS:** All agent signals, regime state, correlation matrix, account equity
**OUTPUTS:** Position sizing directives, risk limits, trade approvals/vetoes, capital allocation

---

### **STRUCTURE DOMAIN AGENTS (3)**

#### **Agent S1: Swing Detector & Structure Mapper**
```
VIDEO SOURCE: #2 (Market Structure), #4 (Timeframes), #7 (CHoCH variants)

RESPONSIBILITIES:
├── Multi-TF Swing Detection
│   • ATR-based ZigZag (5-candle fractal + ATR filter) on 1m→5m/15m/34m/1H/4H/D/W
│   • Outputs: Swing Highs/Lows with timestamps, prices, volume, strength
│   • Maintains swing sequence per timeframe (HH/HL/LH/LL)
│
├── Market Structure State Machine
│   • Per-TF state: BULLISH / BEARISH / RANGING / TRANSITION
│   • BOS Detection: Close-based break of last swing (HH/LL)
│   • CHoCH Detection: TWO variants (per Video #7):
│       1. Candle close beyond swing high/low
│       2. Liquidity sweep + reclaim (wick beyond + close inside)
│   • State transitions logged with confidence scores
│
├── Structure Hierarchy Alignment
│   • Checks HTF→ITF→LTF alignment (Video #4: "HTF her zaman LTF'den büyüktür")
│   • Flags conflicts: e.g., Daily BULLISH but 4H BEARISH
│   • Outputs: Bias per TF, alignment score (0-100)
│
└── Regime Classification (with Agent S3)
    • ADX + Structure + Volume + Seasonality → Regime label
    • Outputs: TREND / RANGE / CHOPPY / BREAKOUT / REVERSAL

PUBLISHES: swings[tf], structure_state[tf], bos_choch_events, bias[tf], alignment_score
SUBSCRIBES: OHLCV[all_tf], ATR[tf]
```

#### **Agent S2: Key Level Registry & Institutional Magnets**
```
VIDEO SOURCE: #3, #4, #5, #8, #9 (Key Levels, WO/MO, Volume Profile, Gaps)

RESPONSIBILITIES:
├── Tiered Level Management (5 Tiers, Video #5)
│   TIER 1 - Institutional: MO, WO, PWO, PMO, Quarterly Opens
│   TIER 2 - Volume-Based: POC, VAH, VAL, HVN, LVN (VPVR)
│   TIER 3 - Structure: Swing H/L, Range H/L/EQ, S/R Flips, BOS/CHoCH levels
│   TIER 4 - Session/Technical: Session Opens, Prev Day H/L/C, VWAP, EMAs, Fibs
│   TIER 5 - Derived: FVG boundaries, OB boundaries, Breaker blocks, Trendlines
│
├── Level Strength Scoring (0-100)
│   Score = Base_Weight × Touch_Count × Volume_At_Test × Recency_Decay × TF_Weight
│   • Monthly > Weekly > Daily > 4H > 1H weighting
│   • Decay: -5%/week since last test
│   • Boost: +20% if volume > 2x avg at test
│
├── Gap & Session Tracking
│   • Weekend gaps: Fri 21:00 vs Mon 00:00 UTC → classification (small/med/large)
│   • Open vs Closed gap status (Video #9)
│   • Session levels: Asia 00:00, London 08:00, NY 13:00, London Close 17:00
│
├── Level Proximity Alerts
│   • Price approaching level ± noise buffer (ATR-based)
│   • Deviation detection: wick beyond level → reclaim
│   • Confluence detection: multiple tier levels overlapping
│
└── Level Invalidation Tracking
    • Marks level as "broken" on confirmed close beyond
    • Triggers S/R flip: broken resistance → new support (and vice versa)

PUBLISHES: levels[tier], level_strength, gap_status, session_levels, proximity_alerts, flips
SUBSCRIBES: OHLCV[all_tf], volume_profile, swings[tf], structure_state[tf]
```

#### **Agent S3: Market Phase & Regime Classifier**
```
VIDEO SOURCE: #1, #3, #8, #9 (Seasonality, Market Phases, Volume Analysis)

RESPONSIBILITIES:
├── Phase Detection (Algorithmic)
│   TRENDING: ADX>25 + clear HH/HL or LH/LL + price vs 200EMA + vol expansion
│   RANGING: 3+ touches range H/L + vol decline at extremes + ADX<20 + price~200EMA
│   CHOPPY: Mixed structure + failed BOS/CHoCH + whipsaws
│   BREAKOUT: ATR spike + vol spike + structure break post-consolidation
│   REVERSAL: Divergence (RSI/MACD) + HTF level test + failed breakout + climactic vol
│
├── Seasonal Regime Overlay
│   Q1 (Jan-Mar): "New Year Flow" - normal sizing
│   Q2 (Apr-Jun): "Spring Transition" - slight reduction
│   Q3 (Jul-Sep): "Summer Lull" - 0.3x size, scalp only, no swing
│   Q4 (Oct-Dec): "Prime Season" - 1.5x size, swing encouraged
│
├── Session Regime
│   Asian (00-08): Range bias, avoid trend entries
│   London (08-17): Breakout bias, best trend entries
│   NY (13-21): Continuation/reversal, high liquidity
│   Overlap (13-17): Highest volume, best execution
│
├── Volatility Regime
│   Realized vol vs 20d avg → HIGH/NORMAL/LOW
│   ATR percentile → expansion/contraction
│
└── Regime Confidence Score
    • 0-100 per regime type
    • Outputs primary + secondary regime
    • Triggers sizing multipliers for Orchestrator

PUBLISHES: regime_primary, regime_secondary, confidence, session_bias, seasonal_mult, vol_regime
SUBSCRIBES: structure_state[tf], levels, OHLCV[tf], ADX, RSI, MACD, ATR, calendar
```

---

### **CONFIRMATION DOMAIN AGENTS (3)**

#### **Agent C1: Pattern Detection Engine**
```
VIDEO SOURCE: #7 (Confirmation Deep Dive), #10 (LTC/SOL Confirmation), #9 (2025 Analysis)

RESPONSIBILITIES:
├── LTF Pattern Detectors (15m/5m/34m) — 6 Patterns
│   1. RECLAIM/WICK REJECTION
│      • Candle wicks beyond level → closes back inside
│      • Lower wick at support / Upper wick at resistance
│      • Min wick/body ratio: 2:1
│
│   2. BREAK & RETEST
│      • C1: Close beyond level (break)
│      • C2: Return to level, reject (wick/close)
│      • C3: Continuation candle
│      • Validates: retest holds level, volume on break > avg
│
│   3. ENGULFING AT LEVEL
│      • Current body completely engulfs prior body AT key level
│      • Direction = bias alignment
│      • Volume > 1.5x average
│
│   4. PIN BAR / HAMMER AT LEVEL
│      • Long wick (>2x body) rejecting level
│      • Small body, close near high (bull) / low (bear)
│      • Forms at swing H/L or key level
│
│   5. LTF STRUCTURE SHIFT (CHoCH/BOS)
│      • On 15m/5m: Swing sequence breaks opposite to HTF bias
│      • E.g., HTF bearish → LTF makes HH then HL
│      • Requires: swing break + volume confirmation
│
│   6. 3-CANDLE SEQUENCE (Video #10 systematic)
│      • C1: Attacks level
│      • C2: Rejects (confirmation candle) — MUST CLOSE
│      • C3: Breaks C2 high/low → TRIGGER
│      • Entry: C3 open or limit at 50% of C2
│
├── Pattern Scoring (0-5★ per Video #7/#10 hierarchy)
│   ⭐⭐⭐⭐⭐ HTF BOS/CHoCH + ITF OB/FVG + LTF Pattern
│   ⭐⭐⭐⭐ HTF Key Level + LTF Breakout + Volume + Pattern
│   ⭐⭐⭐ Range Deviation + Reclaim + LTF CHoCH
│   ⭐⭐ Counter-Trend: HTF Exhaustion + LTF Shift + Divergence
│   ⭐ Scalp Only: Narrative + LTF OB/FVG + Volume Delta
│
├── Confirmation Gate
│   • Minimum thresholds: Scalp 2★, Trend 3★, Rev 4★, Swing 5★
│   • Rejects patterns without closed confirmation candle
│   • Outputs: pattern_type, score, entry_zone, invalidation_level
│
└── Multi-Pattern Confluence
    • Multiple patterns at same level → boosted score
    • Conflicting patterns → flagged for Orchestrator

PUBLISHES: patterns[tf], pattern_scores, entry_zones, invalidation_levels, confirmation_gate_pass
SUBSCRIBES: OHLCV[ltf], levels, structure_state[tf], swings[tf], volume_delta
```

#### **Agent C2: Imbalance/FVG & Order Block Mapper**
```
VIDEO SOURCE: #5, #6, #7, #8, #9, #11 (FVG, OB, Displacement, Mitigation)

RESPONSIBILITIES:
├── Fair Value Gap (FVG) Detection
│   • 3-candle: C1 & C3 non-overlapping wicks
│   • Bullish: C1.low > C3.high | Bearish: C1.high < C3.low
│   • Tracks: 50% fill (equilibrium), 100% fill targets
│   • Age decay: strength -10% per 4H candle unfilled
│   • Classifies: Consequence (trend) vs Equilibrium (range)
│
├── Order Block Detection
│   • Last up-candle before down-move (bearish OB)
│   • Last down-candle before up-move (bullish OB)
│   • DISPLACEMENT FILTER (critical): Only OBs with:
│       - Imbalance creation away from OB
│       - Volume delta > 2x average
│       - Strong close (body > 60% range)
│   • Tracks: Proximal (50%), Distal (100%), mitigation status
│
├── Breaker & Mitigation Blocks
│   • Breaker: Failed OB → mitigated → breaks opposite → new S/R
│   • Mitigation: OB partially filled (wick) but holds
│   • State machine per block: ACTIVE → MITIGATED → BREAKER → INACTIVE
│
├── Liquidity Mapping (Video #11, #7, #8, #9)
│   BSL (Buy-Side Liquidity): Swing Highs, Equal Highs, Prev H/L, Range Highs
│   SSL (Sell-Side Liquidity): Swing Lows, Equal Lows, Prev H/L, Range Lows
│   Internal: EQ, mid-range, FVG midpoints, OB midpoints
│   External: Range H/L, Session H/L, Weekly/Monthly H/L, ATH/ATL
│
├── Sweep Detection Algorithm
│   1. Price spikes beyond level (wick)
│   2. Candle closes BACK INSIDE level (reclaim)
│   3. Volume spike on sweep candle (>2x avg)
│   4. LTF confirmation pattern forms at level
│   5. SIGNAL: Sweep + Reclaim = High prob reversal entry
│
└── Target Projection
    • FVG: 50% (EQ) → 100% fill
    • OB: Proximal → Distal
    • Liquidity: Internal (range trades) vs External (trend/swing)
    • Structure: Next swing H/L, WO/MO, Range extremes

PUBLISHES: fvgs, order_blocks, breaker_blocks, mitigation_blocks, liquidity_pools, sweeps, targets
SUBSCRIBES: OHLCV[all_tf], swings[tf], volume_delta, levels, structure_state[tf]
```

#### **Agent C3: Po3 Session Cycle & Intraday Flow**
```
VIDEO SOURCE: #11 (Power of 3 Part 2), #4 (Timeframes), #9 (Session Rules)

RESPONSIBILITIES:
├── Po3 Daily Cycle Classifier
│   ACCUMULATION (00:00-08:00 UTC / Asian)
│     • Range detection: Asian High/Low
│     • Low volume, choppy, accumulation signatures
│     • Output: range_boundaries, accumulation_strength
│
│   MANIPULATION (08:00-13:00 UTC / London)
│     • Deviation detection: wick beyond Asian range
│     • Direction classification: Up deviation / Down deviation
│     • Sweep validation: reclaim + volume + confirmation
│     • Output: manipulation_direction, sweep_validated, bias
│
│   DISTRIBUTION (13:00-21:00 UTC / NY)
│     • True directional move detection
│     • Volume expansion + structure break (BOS/CHoCH)
│     • Target: Opposite liquidity (SSL for longs, BSL for shorts)
│     • Trail management: behind 1H/4H structure
│     • Output: distribution_active, target_liquidity, trail_level
│
├── Session Transition Signals
│   • London Open (08:00): Range break probability
│   • NY Open (13:00): Continuation/reversal probability
│   • London Close (17:00): Profit-taking, range-bound signal
│
├── Custom 34m Timeframe (Video #5, #6)
│   • Resampled 1m→34m for OB alignment
│   • Used for: Scalp entry refinement, tight stops
│
└── Intraday Bias Output
    • Current phase + bias (LONG/SHORT/NEUTRAL)
    • Valid entry windows per phase
    • Session-specific risk multipliers

PUBLISHES: po3_phase, asian_range, manipulation_bias, distribution_target, session_signals, intraday_bias
SUBSCRIBES: OHLCV[1m/5m/15m/34m/1H], volume, levels, structure_state[tf], swings[tf]
```

---

### **EXECUTION DOMAIN AGENTS (3)**

#### **Agent E1: Position Sizer & Risk Calculator**
```
VIDEO SOURCE: #5, #6, #7, #8 (Risk Parameters, 50/25/25, Structure Stops)

RESPONSIBILITIES:
├── Risk-Based Position Sizing
│   Formula: Size = (Equity × Risk%) / |Entry - Stop|
│   • Standard: 2% (1R) | Counter-trend: 1% (0.5R) | Scalp: 1-2%
│   • Round down to exchange lot size
│   • Verification: (Entry - Stop) × Size = Risk Amount
│
├── Structure-Based Stop Placement
│   • Trend: Beyond invalidation (last swing H/L + ATR buffer)
│   • Range: Beyond range extreme (deviation wick + buffer)
│   • Counter-trend: Beyond exhaustion pivot (divergence + buffer)
│   • Scalp: LTF swing (15m/5m) + spread buffer
│   • NEVER fixed pip/ATR stops — always structure-derived
│
├── Risk Limit Enforcement
│   • Max daily loss: 6% (3R) → hard stop signal to Orchestrator
│   • Max drawdown: 15% → 50% size reduction signal
│   • Max concurrent: 6% (3×2R) → position count limit
│   • Correlation check: DXY, BTC.D, ETH/BTC → sector exposure cap 4%
│
├── Dynamic Risk Adjustment
│   • Consumes: Regime (Agent S3), Seasonal mult, Session bias
│   • Applies multipliers: Q3=0.3x, Q4=1.5x, News=0.5x, Asian=0.5x
│   • Win streak/loss streak adjustments (Kelly-inspired)
│
└── Pre-Trade Risk Report
    • For each proposed trade: R-multiple, max loss, heat impact
    • Correlation overlap with existing positions
    • Approval/Rejection with reason

PUBLISHES: position_size, stop_price, risk_amount, risk_limits, pre_trade_report
SUBSCRIBES: entry_zone, invalidation_level, regime, equity, open_positions, correlation_matrix
```

#### **Agent E2: Trade Manager (Entry, Partial TP, Trailing)**
```
VIDEO SOURCE: #7, #8 (50/25/25, Winning Trade Mentality, Runner Trailing)

RESPONSIBILITIES:
├── Entry Execution
│   • Limit orders at zone (key level ± noise buffer) — NO market chase
│   • Scale-in logic (optional):
│       - 50% on confirmation candle close
│       - 25% on retest of level
│       - 25% on continuation (break of confirmation candle)
│   • OR full position on confirmation close (aggressive mode)
│
├── Mandatory 50/25/25 Partial TP (Video #7, #8)
│   TP1 (50% at 1R / First Target):
│     • Target: First FVG fill / Supply-Demand zone / 1R
│     • Action: Close 50%, move SL → Breakeven (Entry)
│     • Tag: "FREE_TRADE" — risk removed
│
│   TP2 (25% at 2R / Second Target):
│     • Target: Next key level (swing H/L, WO/MO, Range extreme)
│     • Action: Close 25%, trail remaining 25% behind ITF structure
│
│   TP3 - RUNNER (25% — Swing Target):
│     • Target: HTF liquidity (BSL/SSL), Major S/R, Weekly/Monthly
│     • Trail: Behind ITF (4H/1H) swing structure
│     • Exit: Structure break against position OR Friday close
│     • Compound Math: 1.36R → 14.64R over time (Video #7)
│
├── Stop Management
│   • Initial: Structure-based (from Agent E1)
│   • After TP1: Move to Breakeven (mandatory)
│   • After TP2: Trail behind ITF swings (4H/1H)
│   • NEVER widen stop. Only tighten or trail.
│
├── Position State Machine
│   PENDING → ACTIVE → TP1_HIT (BE) → TP2_HIT (TRAIL) → RUNNER_ACTIVE → CLOSED
│   Tracks: entry_price, current_sl, tp_levels_hit, runner_trail_level
│
└── Time-Based Exits
    • Scalp: Max 4H hold, force close at session end
    • Intraday: Max 1 day, force close NY close
    • Swing: Max 2 weeks, review weekly
    • News: Max 2h post-event

PUBLISHES: entry_orders, tp_orders, trail_updates, position_state, close_signals
SUBSCRIBES: confirmation_signals, position_size, stop_price, targets, structure_state[tf], swings[tf]
```

#### **Agent E3: Portfolio Guardian & Correlation Monitor**
```
VIDEO SOURCE: #3, #5, #8, #9 (Correlation, Sector Exposure, Intermarket)

RESPONSIBILITIES:
├── Real-Time Correlation Matrix
│   • DXY ↔ EURUSD/GBPUSD/AUDUSD (inverse -0.85 to -0.95)
│   • BTC.D ↔ Alts (inverse -0.7 to -0.9)
│   • ETH/BTC ↔ Alt/BTC (leadership)
│   • Gold ↔ DXY (inverse -0.8 to -0.9)
│   • Oil ↔ USDCAD (positive +0.6 to +0.8)
│   • BTC ↔ NASDAQ/SPX (variable 0.3-0.7)
│   • Recalculated daily (20d rolling)
│
├── Sector Exposure Tracking
│   • Crypto: BTC, ETH, Alts, DeFi, AI, Gaming, Layer1
│   • Forex: USD pairs, Crosses, Gold, Commodities
│   • Directional exposure: Net Long/Short per sector
│   • Rule: Long BTC + Long ETH + Long ALT = 1 BET (max 4% / 2R)
│
├── Portfolio Heat Metrics
│   • Net Delta: Σ (Position_Size × Direction × Beta)
│   • Timeframe Exposure: % capital in Scalp/Intraday/Swing
│   • Directional Concentration: Max 2 trades same direction
│   • Liquidity Risk: Position size vs 24h volume (<1%)
│
├── Emergency Controls
│   • Daily -6%: FLATTEN ALL → notify Orchestrator
│   • DD -15%: REDUCE 50% → block new entries
│   • Correlation spike (>0.9): Auto-reduce correlated positions
│   • News event (CPI/FOMC): Pre-flatten 50% 30min prior
│
├── Performance Attribution
│   • P&L by: Agent, Setup, Regime, Timeframe, Session, Pair
│   • Win%, Expectancy, R-multiple, Sharpe per bucket
│   • Agent contribution to total P&L
│
└── Parameter Optimization Feedback
    • Weekly: Winning setups → increase allocation
    • Weekly: Losing setups → decrease allocation / tighten gates
    • Monthly: Bayesian optimization of confirmation thresholds

PUBLISHES: correlation_matrix, sector_exposure, heat_metrics, emergency_signals, performance_attribution, optimization_signals
SUBSCRIBES: open_positions, trades, market_data[intermarket], regime, equity_curve
```

---

## 🔄 AGENT COMMUNICATION PROTOCOL

### Message Bus (Event-Driven)
```
TOPICS:
├── market.data.ohlcv.{tf}           → All agents
├── market.data.volume_profile       → S2, C2
├── market.data.intermarket          → S3, E3
├── structure.swings.{tf}            → S1→S2,S3,C1,C2,E1,E2
├── structure.state.{tf}             → S1→All
├── structure.bos_choch              → S1→C1,C2,E1,E2
├── levels.registry                  → S2→C1,C2,E1
├── levels.proximity_alert           → S2→C1,E1
├── regime.classification            → S3→Orchestrator,E1,E2
├── patterns.detected                → C1→Orchestrator,E1,E2
├── patterns.confirmation_gate       → C1→Orchestrator,E1
├── fvg.orderblocks.liquidity        → C2→C1,E1,E2
├── sweeps.detected                  → C2→C1,E1,E2
├── po3.phase                        → C3→Orchestrator,E1,E2
├── risk.sizing                      → E1→E2,Orchestrator
├── risk.pre_trade_report            → E1→Orchestrator
├── execution.orders                 → E2→Exchange,Orchestrator
├── execution.position_state         → E2→Orchestrator,E3
├── portfolio.correlation            → E3→Orchestrator,E1
├── portfolio.heat                   → E3→Orchestrator
├── portfolio.emergency              → E3→Orchestrator (HIGH PRIORITY)
└── performance.attribution          → E3→Orchestrator (batch)
```

### Signal Flow Example: Trend Continuation Long
```
1. S1: Daily BULLISH, 4H pullback to HL → publishes bias[4H]=BULLISH_PULLBACK
2. S2: Price approaching Daily OB (Tier 3) + Weekly Open (Tier 1) confluence → proximity_alert
3. C3: Po3 phase = DISTRIBUTION, bias = LONG → intraday_bias=LONG
4. C1: 15m Break & Retest at OB level → pattern=BREAK_RETEST, score=4★, entry_zone, invalidation
5. C2: FVG below → target 50% fill, SSL at swing low → targets
6. E1: Size = 2% risk, stop = invalidation (below OB), pre_trade_report=APPROVED
7. Orchestrator: Checks correlation (E3), regime (S3), heat → APPROVES
8. E2: Places limit at entry_zone, sets TP1/TP2/TP3, SL=stop
9. Trade fills → E2 manages: TP1→BE, TP2→Trail, Runner→HTF liquidity
10. E3: Tracks heat, correlation, attribution
```

---

## 🎛️ ORCHESTRATOR DECISION MATRIX

| Scenario | Structure Agent | Confirmation Agent | Execution Agent | Orchestrator Decision |
|----------|-----------------|-------------------|-----------------|----------------------|
| HTF Bull + ITF Pullback + LTF Confirm (4★) | ✅ Long bias | ✅ 4★ Pattern | ✅ Size OK | **APPROVE** (TC setup) |
| HTF Bear + ITF Rally + LTF Confirm (3★) | ✅ Short bias | ✅ 3★ Pattern | ✅ Size OK | **APPROVE** (TC setup) |
| HTF Range + Deviation + Reclaim (3★) | ✅ Range | ✅ 3★ Pattern | ✅ Size OK | **APPROVE** (RP setup) |
| HTF Bear + LTF Reversal (4★) | ⚠️ Bear bias | ✅ 4★ Rev pattern | ✅ 0.5R Size | **APPROVE** (REV setup) |
| HTF Bull + LTF Short (2★) | ❌ Bull bias | ⚠️ 2★ only | ❌ Reject | **VETO** (insufficient confluence) |
| Daily -6% hit | Any | Any | Any | **FLATTEN ALL** (emergency) |
| DD -15% | Any | Any | Any | **REDUCE 50%, BLOCK NEW** |
| Correlation spike BTC+ETH+ALT | Any | Any | Any | **REDUCE CORRELATED** |

---

## 📊 AGENT PERFORMANCE KPIs

| Agent | Primary KPI | Secondary KPIs | Review Cadence |
|-------|-------------|----------------|----------------|
| **Orchestrator** | Portfolio Sharpe, Max DD | Capital efficiency, Veto accuracy | Daily |
| **S1 Swing/Structure** | Structure accuracy % | BOS/CHoCH precision, Swing detection lag | Weekly |
| **S2 Levels** | Level hold rate % | Strength score calibration, Flip accuracy | Weekly |
| **S3 Regime** | Regime classification accuracy | Transition detection speed | Weekly |
| **C1 Patterns** | Confirmation gate pass rate | Pattern→win% mapping, False positive rate | Weekly |
| **C2 FVG/OB** | Target hit rate (50%/100%) | Sweep detection precision | Weekly |
| **C3 Po3** | Phase bias accuracy | Session P&L attribution | Daily |
| **E1 Sizing** | Risk accuracy (actual vs target) | Stop placement quality | Daily |
| **E2 Trade Mgmt** | 50/25/25 execution rate | Runner capture %, Trail efficiency | Daily |
| **E3 Guardian** | Emergency trigger accuracy | Correlation forecast accuracy | Daily |

---

## 🚀 IMPLEMENTATION ROADMAP

### Phase 1: Core Infrastructure (Week 1-2)
- [ ] Market Data Hub (multi-TF OHLCV, volume, intermarket)
- [ ] Message Bus (Redis/RabbitMQ topics above)
- [ ] Agent Base Class (publish/subscribe, health checks, config)
- [ ] Orchestrator skeleton (risk budget, veto logic)

### Phase 2: Structure Domain (Week 2-3)
- [ ] S1: Swing Detection (ATR ZigZag) + Structure State Machine
- [ ] S2: Level Registry (5 tiers) + Strength Scoring
- [ ] S3: Regime Classifier (ADX + Structure + Volume + Seasonality)

### Phase 3: Confirmation Domain (Week 3-4)
- [ ] C1: 6 Pattern Detectors + 0-5★ Scoring + Confirmation Gate
- [ ] C2: FVG/OB/Breaker Mapper + Liquidity Pools + Sweep Detection
- [ ] C3: Po3 Session Classifier + 34m Resampler

### Phase 4: Execution Domain (Week 4-5)
- [ ] E1: Position Sizer (structure stops) + Risk Limits
- [ ] E2: Trade Manager (50/25/25, Trailing, State Machine)
- [ ] E3: Portfolio Guardian (Correlation, Heat, Emergency)

### Phase 5: Integration & Backtest (Week 5-6)
- [ ] End-to-end signal flow testing
- [ ] Historical backtest (2022-2025) with agent logs
- [ ] Parameter optimization (Bayesian on confirmation thresholds)
- [ ] Paper trading deployment (2 weeks)
- [ ] Live deployment with 10% capital

---

## 💡 KEY DESIGN PRINCIPLES (FROM VIDEOS)

1. **Single Responsibility** — Each agent owns ONE complete analytical domain
2. **HTF Bias Wins** — Orchestrator enforces: no trades against Daily/Weekly structure without 3+ confluence
3. **Confirmation Mandatory** — C1 gate: no entry without closed confirmation candle + minimum ★
4. **Structure Stops Only** — E1 never uses fixed ATR/pip stops; stop = thesis invalidation
5. **50/25/25 Non-Negotiable** — E2 enforces mathematically; this is where edge compounds
6. **Runner = Compound Alpha** — 25% runner trailed behind ITF structure captures outliers
7. **Correlation = Single Bet** — E3 treats correlated positions as one position for risk
8. **Seasonal Sizing Free Alpha** — 0.3x Q3, 1.5x Q4 auto-applied by E1
9. **Journal Everything** — Every agent logs structured decisions for post-trade attribution
10. **Veto > Approve** — Orchestrator default is NO; agents must prove confluence

---

*This agent team directly implements the complete methodology from 26 Efloud videos. Each agent is independently testable, replaceable, and auditable. The Orchestrator provides the only execution gateway, ensuring risk discipline.*