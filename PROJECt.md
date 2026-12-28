# Project: Personal AI Investing Platform on Kite (v5)

> **Pitch:** my own investing co-pilot. A Django backend connected to **my Zerodha account via Kite Connect** syncs my real holdings, analyses risk, reads financial news, runs an AI research agent and a ladder of ML models, paper-trades their ideas through a double-entry ledger, and only ever places a real order **after I confirm it in the app**. A **goal planner** turns yearly targets into monthly plans ("₹40k this month → which goals, which instruments"), and an **opportunity explorer** compares stocks, IPOs, mutual funds, bonds, FDs, small savings, REITs and gold on one yardstick, and an **equity research engine** produces cited, analyst-style reports (including "nothing attractive right now"). Every model is scored against simple baselines, so I know what actually works.
>
> **Single user (me), multiple devices.** Client = **React web app first** (TypeScript, installable as a PWA on my phone), **React Native later**, both on the same API and a shared, generated TypeScript client.
> **Rust** in three bounded places: a replay simulator (Phase 1.5), optional compute kernels (Phases 8, 9.5) and the real-time engine (Phase 12).
> **Backend: built by hand.** Claude is for reviews and concept questions.
> **Companion files:** `Python_Django_AI_Learning.md` · `Interview_Prep_Plan_Senior_Bar.md`

---

## Table of Contents

0. Overview (stages, ground rules, compliance)
1. Requirements & capacity
2. Architecture
3. Data model
4. Domain events
5. API contract (client-facing)
6. Jobs, queues & streams
7. Stage A phases (free Personal plan) — Phases 0–11 (incl. 1.5, 9.5–9.7)
8. Stage B phases (₹500 Connect plan) — Phases 12–14
9. Client track — Web W1–W8, then React Native N1–N4
10. ML methodology & eval rules
11. Risks & mitigations
12. Interview mapping
13. Definition of done · tracker · ADRs
14. Learning track: personal finance for builders

---

## 0. Overview

### 0.1 Two stages

| Stage | Kite plan | Cost                   | What Kite gives you                                         | Market data comes from                                             |
| ----- | --------- | ---------------------- | ----------------------------------------------------------- | ------------------------------------------------------------------ |
| **A** | Personal  | Free                   | Orders, GTT, alerts, holdings, positions, funds, margins    | A separate free EOD source (decide in an ADR)                      |
| **B** | Connect   | ₹500/month per API key | Everything in A + live WebSocket ticks + historical candles | Kite (within its terms) + the Stage A source for long-term history |

Stage A is a complete, useful product on its own. Upgrade to Stage B only when Stage A's CORE work is done.

### 0.2 Compliance constraints (from Zerodha's docs and forum — re-check before each stage)

| Constraint                                                                                                                                     | Design consequence                                                                                                                                                                            |
| ---------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Kite Connect is for **personal use**; one client per app; data can't be shown on other platforms                                               | Single-user system. Never expose Kite data publicly or to other people                                                                                                                        |
| Terms restrict building databases / permanent copies of content (clause 4(b) as quoted on the forum) — **not yet confirmed for your use case** | **Email Zerodha compliance before Phase 4 and Phase 12.** Until answered: store only your own account data + derived features from Kite; take long-term price history from the Stage A source |
| **Daily manual login** required; tokens can't be auto-refreshed                                                                                | Kite Session Manager (Phase 2): morning push → you log in → backend exchanges the token                                                                                                       |
| **Static IP required for API order placement** (from 1 Apr 2026); data endpoints work from any IP; ~10 orders/sec cap                          | Order placement runs from a small VPS with a whitelisted static IP; everything else can run anywhere                                                                                          |
| Fully automated trading without exchange approval is a grey area (clause 2(e) as quoted on the forum)                                          | **Human-in-the-loop**: the system proposes, you confirm in the app, then it places                                                                                                            |

### 0.3 Ground rules

1. Every phase ends with something that **runs**, plus **tests**.
2. Every non-obvious decision gets an ADR in `DECISIONS.md`.
3. Tasks are **(CORE)** or **(ADV)**. A phase is done when its CORE tasks pass acceptance.
4. Don't start phase N+1 until phase N's CORE acceptance passes.
5. Scope is fixed; new ideas go into `IDEAS.md`.
6. Money is `Decimal`; timestamps stored UTC, shown IST.
7. **Real-money execution is OFF by default** and can only be enabled through the gate in Phase 11.
8. Secrets (Kite API secret, access tokens) are encrypted at rest and never logged.

### 0.4 Non-goals

- No multi-user features; no public data display
- No fully automatic real trading
- No F&O, intraday scalping or high-frequency anything (equity delivery only)
- No microservices; no Kubernetes (ADV stretch at the very end)
- No public website: the web app is private (login required, not indexed) and never shows Kite data to anyone else

### 0.5 Timeline (~15 hrs/week)

| Track                                             | Duration                    |
| ------------------------------------------------- | --------------------------- |
| Stage A CORE (Phases 0–11, incl. 1.5 and 9.5–9.7) | ~23–26 weeks                |
| Stage B CORE (Phases 12–14)                       | ~5–6 weeks                  |
| All ADV tasks                                     | +8–10 weeks                 |
| Web client track                                  | in parallel, ~5 weeks total |
| React Native port                                 | after Stage A, ~3–4 weeks   |

You can start interviewing after **Phase 5**: by then you have the session manager, portfolio sync, ledger and concurrency to talk about.

---

## 1. Requirements & Capacity

### 1.1 Functional

| ID  | Requirement                                                                                                                                                                                       | Stage                 |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------- |
| F1  | Log in to my app on my devices (JWT + device sessions)                                                                                                                                            | A                     |
| F2  | Daily Kite login flow from the web app (desktop or phone browser); system knows whether a valid Kite session exists                                                                               | A                     |
| F3  | Sync real holdings, positions, funds and order history; daily snapshots                                                                                                                           | A                     |
| F4  | Portfolio analytics: P&L, allocation, sector exposure, concentration, volatility, drawdown, correlation                                                                                           | A                     |
| F5  | EOD prices + corporate actions for my holdings and watchlist (free source)                                                                                                                        | A                     |
| F6  | News ingestion, AI enrichment, "why did my stock move?" with citations                                                                                                                            | A                     |
| F7  | Paper portfolio with double-entry ledger; strategies and models trade it                                                                                                                          | A                     |
| F8  | ML model ladder with backtests, baselines, shadow mode                                                                                                                                            | A (EOD), B (intraday) |
| F9  | Evening AI report on my holdings + watchlist (in-app + Excel)                                                                                                                                     | A                     |
| F10 | Trade proposals with risk checks; confirm in the app → real order (gated)                                                                                                                         | A                     |
| F11 | Stop-loss suggestions placed as GTT after confirmation                                                                                                                                            | A                     |
| F12 | Notifications (web push from the installed web app; mobile push after the React Native port): login reminder, proposals, fills, anomalies, report ready, thesis at risk                           | A                     |
| F13 | Live prices in the app + real-time price/anomaly alerts                                                                                                                                           | B                     |
| F14 | Intraday features and models; historical candle backfill within terms                                                                                                                             | B                     |
| F15 | Mutual fund holdings and SIPs synced read-only from Coin; NAV history from a public source                                                                                                        | A                     |
| F16 | **Goal planner:** life goals → yearly targets → monthly plans → action lists; monthly and yearly reviews                                                                                          | A                     |
| F17 | **Monthly budget allocation:** "₹X this month" split across goals and horizon buckets, with shortfall options                                                                                     | A                     |
| F18 | **Income goal:** "₹X/month" → corpus per option, best mix, SIP needed, reality check                                                                                                              | A                     |
| F19 | **Opportunity explorer:** stocks, ETFs, IPOs, mutual funds, G-secs/T-bills/SDLs, RBI bonds, NCDs, FDs, small savings, REITs/InvITs, gold — ranked per goal with reasons and data dates            | A                     |
| F21 | **Equity research engine:** research runs (screen → dossiers → comparison → report), document intelligence with citations, valuation scenarios, thesis monitoring, research history and scorecard | A                     |
| F20 | **IPO module:** calendar, offer-document analysis, subscription tracking, allotment odds, decision card, outcome tracking                                                                         | A                     |

### 1.2 Non-functional (fill in)

| ID  | Requirement                                                                    | Target      |
| --- | ------------------------------------------------------------------------------ | ----------- |
| N1  | Morning brief ready after Kite login                                           | < __ min    |
| N2  | Evening report ready after close (15:30 IST)                                   | by **:**    |
| N3  | LLM spend                                                                      | ₹__ / month |
| N4  | Proposal → order placed after confirmation                                     | < __ s      |
| N5  | Tick → screen latency (Stage B)                                                | < __ s      |
| N6  | Order state known with certainty after a timeout                               | within __ s |
| N7  | Zero duplicate real orders, ever                                               | invariant   |
| N8  | Ledger balances; paper cash/positions never negative                           | invariant   |
| N9  | Hard risk limits never exceeded (per-order value, daily loss, allowed symbols) | invariant   |

### 1.3 Capacity (single user, but still estimate)

| Quantity                           | Formula                                         | Your number |
| ---------------------------------- | ----------------------------------------------- | ----------- |
| Universe size                      | holdings + watchlist + benchmark index          |             |
| EOD rows/year                      | universe × ~250                                 |             |
| 10-year EOD backfill (free source) | universe × 2,500                                |             |
| Model features/day                 | universe × features                             |             |
| Backtest compute                   | universe × years × strategies × folds           |             |
| Stage B ticks/day                  | subscribed instruments × updates/sec × 22,500 s |             |
| LLM calls/day                      | universe × agent steps                          |             |

---

## 2. Architecture

```
 ┌──────── Web app (React + TS, PWA) ──── later: React Native app ───────┐
 │ REST (JWT)    WebSocket (Stage B)    Web push    Kite login (redirect) │
 └─────┬───────────────┬───────────────────▲──────────────┬──────────────┘
       ▼               ▼                   │              │ redirect with request_token
 ┌───────────┐   ┌────────────┐     ┌──────┴──────┐       ▼
 │ API (DRF) │   │ WS gateway │     │ Notify      │  ┌────────────────────┐
 │ + Kite    │   │ (Channels) │     │ workers     │  │ Kite Session       │
 │ callback  │   └─────▲──────┘     └──────▲──────┘  │ Manager            │
 └─────┬─────┘         │                   │         └─────────┬──────────┘
       │         Redis: cache · locks · rate limits · Streams (events, ticks)
       ▼                                                         │
 ┌───────────────────────── PostgreSQL + pgvector ──────────────┴──────────┐
 │ account sync · prices · ledger · proposals · orders · ML features/models│
 │ outbox · inbox · news · research · evals                                │
 └──────▲───────────────────────────▲───────────────────────────▲──────────┘
        │                           │                           │
 Celery workers (ingest · kite-sync · ml · ai · reports · notify)   Beat (calendar-aware)
        │
 ┌──────┴──────────────── External ───────────────────────────────────────┐
 │ Kite Connect REST (any IP)  │ Broker Gateway on static-IP VPS (orders) │
 │ EOD price source · News RSS · LLM provider · Push provider · S3/MinIO  │
 └────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Components

| Component                  | Responsibility                                                                                                     | Key failure mode                     |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------ | ------------------------------------ |
| `marketdata` (pure Python) | Providers (EOD source, news, Kite account, Kite data in B), resilience tools, market calendar                      | Provider down, schema drift          |
| `accounts`                 | My app login, devices, refresh-token rotation                                                                      | Token theft                          |
| `kite_session`             | Daily login, token exchange, encrypted storage, session state machine                                              | Expired session mid-job              |
| `portfolio_sync`           | Holdings/positions/funds/orders sync, snapshots, drift detection                                                   | Partial sync, stale data             |
| `analytics`                | Risk & performance metrics                                                                                         | Wrong math on corporate actions      |
| `prices`                   | EOD bars, indicators, corporate actions                                                                            | Duplicates, gaps                     |
| `paper`                    | Double-entry ledger, paper orders, fill simulation                                                                 | Unbalanced ledger, lost updates      |
| `events`                   | Outbox, relay, consumers, inbox dedupe                                                                             | Lost/duplicate events                |
| `news` + `ai`              | Ingestion, enrichment, RAG, agent                                                                                  | Cost, injection, invalid JSON        |
| `ml`                       | Features, training, backtests, registry, shadow mode, drift                                                        | Leakage, overfitting                 |
| `execution`                | Proposals, risk engine, broker gateway, reconciliation, kill switch                                                | **Duplicate or unknown real orders** |
| `notifications`            | Web push (Stage A), mobile push (after the RN port), in-app notification centre                                    | Duplicates, expired subscriptions    |
| `realtime` (B)             | **Rust** real-time engine (Kite ticker, features, alert candidates) + Python WS fan-out to the app and alert rules | Slow consumers, reconnects           |
| `evals`                    | Scoring vs baselines, significance                                                                                 | Lookahead, small samples             |
| `deep_research`            | Research runs, documents, dossiers, valuation, theses, scorecard                                                   | Invented numbers, lookahead, cost    |

### 2.2 Repo structure

```
invest-copilot/
├── pyproject.toml · docker-compose.yml · Makefile
├── .github/workflows/ci.yml
├── README.md · DECISIONS.md · IDEAS.md · RUNBOOK.md · COMPLIANCE.md
├── marketdata/          # pure Python: providers/, resilience/, calendar.py
├── config/              # settings, asgi, celery, routers
├── apps/
│   ├── accounts/ kite_session/ portfolio_sync/ analytics/ prices/
│   ├── paper/ events/ news/ research/ ml/ execution/ notifications/
│   ├── realtime/ evals/ deep_research/
├── ai/                  # client, prompts/, schemas, rag, agent
├── ml/                  # features/, models/, backtest/, registry/ (training code, no Django)
├── gateway/             # broker gateway service deployed on the static-IP VPS
├── ops/                 # load tests, chaos, backup/restore
├── web/                 # React + TypeScript client (Vite), PWA
├── mobile/              # React Native client (after Stage A)
├── packages/api-client/ # TypeScript types + client generated from the OpenAPI schema (shared by web and mobile)
├── contracts/           # JSON Schemas + sample messages shared by Rust and Python
├── rust/                # replay simulator, compute kernels (PyO3), real-time engine
└── tests/               # unit · integration · concurrency · property · backtest-leakage
```

`COMPLIANCE.md` records every Kite terms question you asked, the answer, and the date.

---

## 3. Data Model

### 3.1 Identity & Kite session

| Model              | Fields                                                                                                                                 | Notes                                  |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------- |
| `User`             | email, password hash, token_version                                                                                                    | Just you, but built properly           |
| `Device`           | user FK, platform, app_version, last_seen_at                                                                                           |                                        |
| `RefreshToken`     | device FK, family_id, token_hash, parent FK, used_at, revoked_at, expires_at                                                           | Hashes only                            |
| `PushToken`        | device FK, provider (WEB_PUSH / FCM / APNS), endpoint or token, keys (web push), is_valid                                              |                                        |
| `KiteSession`      | trading_date, state (NO_SESSION/LOGIN_PENDING/ACTIVE/EXPIRED/FAILED), access_token (**encrypted**), login_at, expires_hint, last_error | unique(trading_date)                   |
| `KiteLoginAttempt` | state_nonce, created_at, consumed_at                                                                                                   | CSRF protection for the login redirect |

### 3.2 Account mirror (your own data from Kite)

| Model              | Fields                                                                                                                               | Notes                               |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------- |
| `Instrument`       | instrument_token, exchange, tradingsymbol, name, isin, segment, tick_size, lot_size, refreshed_on                                    | unique(exchange, tradingsymbol)     |
| `HoldingSnapshot`  | as_of, instrument FK, qty, avg_price, last_price, pnl, day_change                                                                    | unique(as_of, instrument)           |
| `PositionSnapshot` | as_of, instrument FK, qty, avg_price, pnl                                                                                            |                                     |
| `FundsSnapshot`    | as_of, available_cash, used_margin                                                                                                   |                                     |
| `BrokerOrder`      | broker_order_id, tag, status, instrument FK, side, qty, price, trigger_price, filled_qty, avg_price, placed_at, updated_at, raw JSON | unique(broker_order_id); index(tag) |
| `BrokerTrade`      | trade_id, broker_order FK, qty, price, ts                                                                                            | unique(trade_id)                    |
| `SyncRun`          | kind, started_at, finished_at, status, counts, error                                                                                 | Observability for sync jobs         |

### 3.3 Market data (Stage A source; Kite data in Stage B per compliance)

| Model              | Fields                                                 | Notes                                                                           |
| ------------------ | ------------------------------------------------------ | ------------------------------------------------------------------------------- |
| `Stock`            | symbol, isin, name, sector, is_active                  | Mapped to `Instrument`                                                          |
| `TradingDay`       | date, is_open, session_open, session_close             |                                                                                 |
| `CorporateAction`  | stock FK, type, ex_date, ratio, amount                 | unique(stock, type, ex_date)                                                    |
| `PriceBar`         | stock FK, interval, ts, OHLC (Decimal), volume, source | unique(stock, interval, ts); partition by month when intraday arrives (Stage B) |
| `AdjustmentFactor` | stock FK, effective_before, cumulative_factor          |                                                                                 |

### 3.4 Paper trading & ledger

| Model                | Fields                                                                                                       | Notes                               |
| -------------------- | ------------------------------------------------------------------------------------------------------------ | ----------------------------------- |
| `PaperPortfolio`     | name, strategy FK (nullable), version                                                                        | One per strategy/model + one manual |
| `LedgerAccount`      | portfolio FK, kind (CASH_AVAILABLE/CASH_RESERVED/FEES/MARKET/SEED), balance, version                         | check(balance ≥ 0) on user cash     |
| `JournalTransaction` | kind, reference, idempotency_key, created_at                                                                 | unique(idempotency_key)             |
| `LedgerEntry`        | transaction FK, account FK, amount                                                                           | Σ per transaction = 0               |
| `PaperPosition`      | portfolio FK, stock FK, qty, reserved_qty, avg_cost, realized_pnl                                            |                                     |
| `PaperOrder`         | portfolio FK, stock FK, side, type, qty, limit/stop price, tif, status, filled_qty, idempotency_key, version |                                     |
| `PaperFill`          | order FK, qty, price, fee, bar_ts                                                                            | unique(order, bar_ts)               |

### 3.5 Execution (real orders)

| Model               | Fields                                                                                                                                                                                               | Notes                           |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------- |
| `ExecutionSettings` | mode (OFF/SHADOW/CONFIRM), max_order_value, max_daily_loss, max_orders_per_day, allowed_symbols, kill_switch, updated_at                                                                             | Singleton; every change audited |
| `TradeProposal`     | source (model/agent/manual), stock FK, side, qty, order_type, price, stop_loss, rationale, risk_check JSON, state (PROPOSED/APPROVED/REJECTED/EXPIRED/SUBMITTED/FAILED), expires_at, idempotency_key |                                 |
| `ExecutionAttempt`  | proposal FK, tag (client order id), request JSON, response JSON, outcome (ACKED/REJECTED/UNKNOWN), created_at                                                                                        | unique(tag)                     |
| `AuditLog`          | actor, action, target, device FK, ip, metadata, created_at                                                                                                                                           | Append-only                     |

### 3.6 ML

| Model          | Fields                                                                                                                                         | Notes                                                                     |
| -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `FeatureSet`   | name, version, definition (code ref), created_at                                                                                               |                                                                           |
| `FeatureRow`   | feature_set FK, stock FK, as_of, values JSON (or wide columns)                                                                                 | unique(feature_set, stock, as_of); **as_of = when the data was knowable** |
| `ModelVersion` | name, version, algo, params, feature_set FK, train_window, artifact_key (S3), metrics JSON, status (TRAINED/SHADOW/ACTIVE/RETIRED), created_at | Model registry                                                            |
| `BacktestRun`  | strategy/model FK, period, folds, costs config, metrics JSON, equity_curve_key                                                                 |                                                                           |
| `Signal`       | model_version FK, stock FK, as_of, kind (direction/volatility/anomaly/regime), value, confidence                                               | unique(model_version, stock, as_of)                                       |
| `DriftReport`  | model_version FK, date, feature_drift JSON, performance_drift JSON                                                                             |                                                                           |

### 3.7 Planner & Explorer (Phases 9.5–9.6)

| Model                                     | Fields                                                                                                                                                                                       | Notes                                   |
| ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| `InvestmentPolicy`                        | target split, max per stock/issuer/bank, satellite cap (stocks + IPOs), emergency-fund months, banned instruments, max risk tier per horizon, tax slab, carry-forward rule, version          | Versioned; re-auth to change            |
| `Assumption`                              | name (inflation, returns per asset class, SWR), value, source, version                                                                                                                       | Every plan records the versions it used |
| `Goal`                                    | kind (INCOME / LUMP_SUM / EMERGENCY_FUND / WEALTH), target, target date, priority, max risk tier, status                                                                                     |                                         |
| `YearlyPlan`                              | fy, goals snapshot, total target, planned events (step-up, rebalancing, maturities), version                                                                                                 |                                         |
| `MonthlyPlan`                             | yearly_plan FK, month, budget, allocation per goal JSON, version, locked_at                                                                                                                  | Immutable once the month starts         |
| `PlannedAction`                           | monthly_plan FK, goal FK, instrument/opportunity FK, amount, channel (KITE_API / KITE_APP / COIN / BANK / POST_OFFICE / RBI_RD), due_date, status (TODO/DONE/SKIPPED), linked proposal/order |                                         |
| `ActualContribution`                      | goal FK, date, amount, instrument, source (SYNC / MANUAL)                                                                                                                                    |                                         |
| `GoalProgress`                            | goal FK, month, planned, actual, variance, projected value, on_track                                                                                                                         |                                         |
| `Plan` (income-goal / feasibility result) | goal FK, inputs, versions used, result JSON                                                                                                                                                  | Immutable                               |
| `CatalogInstrument`                       | code, category, issuer, payout frequency, lock-in, liquidity tier, risk tier, tax treatment, eligibility rules, limits, min amount, channel                                                  |                                         |
| `RateQuote`                               | catalog_instrument FK, rate/yield, kind, source_url, as_of, status (PENDING/VERIFIED/STALE)                                                                                                  | Only VERIFIED quotes are used           |
| `Opportunity`                             | category, ref (instrument/stock/scheme/IPO), attributes JSON (each with as_of), computed_at                                                                                                  |                                         |
| `OpportunityScore`                        | opportunity FK, goal FK, excluded_reason, score, contributions JSON, rank                                                                                                                    |                                         |
| `MfScheme` / `MfMetrics`                  | scheme code, category, plan type, expense ratio, AUM, exit load / rolling returns, tracking difference, as_of                                                                                |                                         |
| `MfHolding` / `MfSip` / `NavHistory`      | read-only holdings and SIPs from Coin; NAVs from a public source                                                                                                                             |                                         |
| `IpoIssue`                                | name, category (MAINBOARD/SME), open/close/listing dates, price band, lot size, issue size, fresh vs OFS %, rhp_url                                                                          |                                         |
| `IpoAnalysis`                             | ipo FK, extracted facts JSON (validated), peer valuation, risks summary, prompt_version                                                                                                      |                                         |
| `IpoSubscription`                         | ipo FK, day, category, multiple                                                                                                                                                              | unique(ipo, day, category)              |
| `IpoDecision`                             | ipo FK, card JSON, my decision, applied lots, allotted lots                                                                                                                                  |                                         |
| `IpoOutcome`                              | ipo FK, listing return, 1m/6m/1y return, index return same windows                                                                                                                           | Tracked for every IPO                   |

### 3.7b Equity research (Phase 9.7)

| Model                 | Fields                                                                                                                                                                                                      | Notes                                            |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ |
| `Document`            | stock FK (nullable for IPOs), type (ANNUAL_REPORT / QUARTERLY_RESULT / PRESENTATION / TRANSCRIPT / SHAREHOLDING / ANNOUNCEMENT / RHP), period, published_at, source_url, s3_key, content_hash, parse_status | unique(content_hash); shared with the IPO module |
| `DocumentFact`        | document FK, kind, value JSON, page, prompt_version, validated, mismatch_note                                                                                                                               |                                                  |
| `FundamentalItem`     | stock FK, period, statement, item, value, as_reported_on, source document FK, page, version                                                                                                                 | Point-in-time; restatements are new versions     |
| `DeepResearchRun`     | goal FK, amount, scope, criteria, as_of, stage, status, budget, cost, outcome (CANDIDATES / WATCH_ONLY / NO_OPPORTUNITY), versions used                                                                     | Checkpointed per stage                           |
| `ScreenResult`        | run FK, stock FK, passed, reasons JSON                                                                                                                                                                      |                                                  |
| `Dossier`             | run FK, stock FK, sections JSON, metrics JSON, red_flags JSON, citations JSON                                                                                                                               |                                                  |
| `Valuation`           | dossier FK, method, assumptions JSON (each with value + source MINE/SUGGESTED/POLICY_DEFAULT + citation), scenarios JSON, sensitivity JSON                                                                  |                                                  |
| `DeepResearchReport`  | run FK, candidates + labels JSON, thesis, risks, why_not, missing_data, citations, file keys                                                                                                                | Immutable                                        |
| `Thesis`              | stock FK, run FK, label, invalidation rules JSON, status (ACTIVE / AT_RISK / INVALIDATED / CLOSED)                                                                                                          |                                                  |
| `ThesisCheck`         | thesis FK, document FK, results JSON, checked_at                                                                                                                                                            |                                                  |
| `DeepResearchOutcome` | run FK, stock FK, label, return 3m/6m/12m, index return same windows                                                                                                                                        | Scorecard                                        |

### 3.8 Platform, news, AI, evals

| Model               | Fields                                                                                       | Notes                                        |
| ------------------- | -------------------------------------------------------------------------------------------- | -------------------------------------------- |
| `OutboxEvent`       | event_id (UUID), aggregate_type, aggregate_id, event_type, payload, created_at, published_at | partial index WHERE published_at IS NULL     |
| `InboxEvent`        | event_id, consumer, processed_at                                                             | unique(event_id, consumer) = consumer dedupe |
| `IdempotencyRecord` | key, request_hash, status, response, expires_at                                              |                                              |
| `NewsArticle`       | url, source, published_at, fetched_at, title, body, content_hash                             | unique(url); index(content_hash)             |
| `ArticleChunk`      | article FK, seq, text, embedding, embedding_model                                            | HNSW index                                   |
| `ArticleInsight`    | article FK, stocks M2M, sentiment, summary, prompt_version, model                            | unique(article, prompt_version)              |
| `LLMCall`           | purpose, model, prompt_version, tokens, cost, latency, trace_id                              |                                              |
| `ResearchRun`       | run_date, status, fencing_token, total_cost                                                  | unique(run_date)                             |
| `StockResearch`     | run FK, stock FK, call, confidence, rationale, evidence, degraded                            | unique(run, stock)                           |
| `Report`            | run FK, kind (MORNING/EVENING), json_payload, file_key                                       |                                              |
| `EvalResult`        | date, strategy, metric, value, n                                                             |                                              |

---

## 4. Domain Events

| Event                                                  | Producer                      | Consumers                                                    |
| ------------------------------------------------------ | ----------------------------- | ------------------------------------------------------------ |
| `KiteSessionActivated` / `KiteSessionExpired`          | kite_session                  | sync scheduler, notifications, gateway                       |
| `HoldingsSynced`                                       | portfolio_sync                | analytics, research universe, notifications (big changes)    |
| `BrokerOrderUpdated`                                   | reconciler / postback handler | execution, notifications, audit                              |
| `BarsIngested`                                         | prices                        | features, paper fill engine (EOD), indicators                |
| `FeaturesComputed`                                     | ml                            | inference, shadow scoring                                    |
| `SignalsGenerated`                                     | ml                            | proposals engine, report                                     |
| `TradeProposed`                                        | execution                     | notifications (approval request)                             |
| `ProposalApproved` / `Rejected` / `Expired`            | execution                     | gateway, audit                                               |
| `PaperOrderFilled`                                     | paper                         | ledger projections, notifications                            |
| `AnomalyDetected`                                      | ml / realtime                 | notifications                                                |
| `ArticleIngested` / `ArticleEnriched`                  | news / ai                     | embeddings, research                                         |
| `ResearchRunCompleted` / `ReportReady`                 | research                      | notifications, evals                                         |
| `TickReceived` (B)                                     | kite ticker                   | WS fan-out, alerts, intraday features                        |
| `RateQuoteVerified` / `InputStale`                     | planner catalog               | re-scoring, re-plan check, notifications                     |
| `MonthlyPlanGenerated` / `MonthEndReviewed`            | planner                       | notifications, goal progress                                 |
| `IpoWindowOpened` / `IpoClosingSoon` / `IpoListed`     | IPO module                    | decision card refresh, push reminder, outcome tracking       |
| `OpportunitiesScored`                                  | explorer                      | monthly plan instrument picks, app cache invalidation        |
| `FilingIngested` / `DocumentParsed`                    | deep_research                 | extraction, thesis checks                                    |
| `DeepResearchStageCompleted` / `DeepResearchCompleted` | deep_research                 | run progress in the app, notifications, scorecard scheduling |
| `ThesisAtRisk`                                         | deep_research                 | notifications                                                |

Envelope: `event_id · type · aggregate_id · occurred_at · schema_version · payload · trace_id`

---

## 5. API Contract (client-facing)

**Conventions:** `/api/v1/` · OpenAPI schema is the source for the generated TypeScript client · `X-App-Version` gate (426; matters once the React Native app exists) · RFC 9457 errors with stable `code` · cursor pagination · ETags · `Idempotency-Key` on all state-changing POSTs · money as strings · UTC timestamps.

| Method   | Endpoint                                                      | Purpose                                                               | Stage                |
| -------- | ------------------------------------------------------------- | --------------------------------------------------------------------- | -------------------- |
| POST     | `/auth/login` · `/auth/refresh` · `/auth/logout-all`          | App auth with rotation + reuse detection                              | A                    |
| GET      | `/kite/session`                                               | Session state for today                                               | A                    |
| POST     | `/kite/login-url`                                             | Returns Kite login URL + one-time state nonce                         | A                    |
| GET      | `/kite/callback?request_token=&state=`                        | Kite redirect target → token exchange                                 | A                    |
| GET      | `/screens/home`                                               | BFF: session state, portfolio summary, alerts, pending proposals      | A                    |
| GET      | `/portfolio/holdings` · `/positions` · `/funds`               | Synced account data                                                   | A                    |
| GET      | `/portfolio/analytics`                                        | Allocation, sectors, concentration, volatility, drawdown, correlation | A                    |
| GET      | `/portfolio/history?from=&to=`                                | Snapshots for charts                                                  | A                    |
| GET      | `/stocks/{symbol}` · `/stocks/{symbol}/bars`                  | Detail, EOD chart                                                     | A                    |
| GET      | `/stocks/{symbol}/news` · POST `/stocks/{symbol}/ask`         | News + RAG                                                            | A                    |
| GET/POST | `/watchlist`                                                  | My watchlist                                                          | A                    |
| GET      | `/paper/portfolios` · `/paper/portfolios/{id}`                | Strategy paper portfolios + P&L                                       | A                    |
| POST     | `/paper/orders`                                               | Manual paper trade                                                    | A                    |
| GET      | `/models` · `/models/{id}`                                    | Registry, metrics, status                                             | A                    |
| GET      | `/signals?date=`                                              | Today's model signals                                                 | A                    |
| GET      | `/proposals?state=`                                           | Trade proposals                                                       | A                    |
| POST     | `/proposals/{id}/approve` · `/reject`                         | Human-in-the-loop decision (re-auth required)                         | A                    |
| GET/PUT  | `/execution/settings`                                         | Mode, limits, kill switch (re-auth required)                          | A                    |
| POST     | `/execution/kill-switch`                                      | Immediate stop                                                        | A                    |
| GET      | `/orders`                                                     | Real broker orders mirror                                             | A                    |
| GET      | `/reports` · `/reports/{id}` · `/reports/{id}/download`       | Report JSON + presigned Excel URL                                     | A                    |
| GET      | `/evals/summary`                                              | Models vs baselines                                                   | A                    |
| GET/PUT  | `/planner/policy`                                             | Investment Policy Statement (versioned; re-auth to change)            | A                    |
| GET/POST | `/goals` · GET `/goals/{id}/progress`                         | Goals and progress                                                    | A                    |
| GET/POST | `/plans/yearly?fy=`                                           | Yearly plan (generate / view)                                         | A                    |
| GET      | `/plans/monthly?month=` · POST `/plans/monthly/{id}/review`   | This month's plan + actions; month-end review                         | A                    |
| POST     | `/planner/allocate`                                           | "₹X this month" → waterfall across goals and buckets                  | A                    |
| POST     | `/planner/income-goal` · `/planner/feasibility`               | Corpus per option, best mix, SIP needed; reality check                | A                    |
| PATCH    | `/actions/{id}`                                               | Mark a manual action done/skipped (with amount)                       | A                    |
| GET      | `/explore?goal={id}&category=`                                | Ranked opportunities with reasons, alternatives and data dates        | A                    |
| GET      | `/explore/instruments?category=`                              | Catalog with latest verified rates + sources                          | A                    |
| GET      | `/ipos?status=upcoming                                        | open                                                                  | listed`·`/ipos/{id}` | IPO calendar, analysis, subscription, decision card, outcome | A   |
| POST     | `/ipos/{id}/decision`                                         | Record my decision and applied/allotted lots                          | A                    |
| GET      | `/mutual-funds/schemes?category=` · `/portfolio/mutual-funds` | Scheme metrics; my MF holdings + SIPs                                 | A                    |
| POST     | `/research/runs` · GET `/research/runs?status=`               | Start a research run from a goal; research history                    | A                    |
| GET      | `/research/runs/{id}` · `/research/runs/{id}/report`          | Stages, progress, cost; final report (JSON) + export links            | A                    |
| GET      | `/research/dossiers/{id}` · `/documents/{id}/facts`           | Company dossier; extracted facts with page references                 | A                    |
| GET/POST | `/research/valuations/{id}/assumptions`                       | View assumptions with sources; accept/override suggestions            | A                    |
| GET      | `/theses?status=` · `/research/scorecard`                     | Thesis monitoring; labels vs outcomes                                 | A                    |
| POST     | `/push/subscriptions` · DELETE `/push/subscriptions/{id}`     | Web push subscription (endpoint + keys)                               | A                    |
| POST     | `/realtime/ticket` · WS `/ws/prices`                          | Live prices                                                           | B                    |
| GET/POST | `/alerts`                                                     | Price/anomaly alert rules                                             | B                    |

---

## 6. Jobs, Queues & Streams

### 6.1 Queues (bulkheads)

`ingest` · `kite-sync` · `ml` (CPU-heavy training/backtests, low concurrency) · `ai` · `reports` · `notify` · `default`

### 6.2 Scheduled jobs (trading-calendar aware)

| Job                                                                 | When                                                   | Requires Kite session? |
| ------------------------------------------------------------------- | ------------------------------------------------------ | ---------------------- |
| `send_login_reminder`                                               | trading days ~08:00 IST, repeat if no session by 09:00 | —                      |
| `sync_instruments`                                                  | daily after login                                      | yes                    |
| `sync_account` (holdings, positions, funds, orders)                 | after login, every N min in market hours, after close  | yes                    |
| `reconcile_orders`                                                  | every 30 s while any order is non-final                | yes                    |
| `ingest_eod_prices`                                                 | after close                                            | no (Stage A source)    |
| `apply_corporate_actions`                                           | pre-open                                               | no                     |
| `ingest_news`                                                       | every 15–30 min                                        | no                     |
| `compute_features` → `run_inference`                                | after EOD ingest                                       | no                     |
| `paper_fill_eod`                                                    | after EOD ingest                                       | no                     |
| `generate_proposals`                                                | after inference                                        | no                     |
| `expire_proposals`                                                  | every minute                                           | no                     |
| `run_daily_research` → `generate_report`                            | after close                                            | no                     |
| `score_signals_and_predictions`                                     | next trading day after close                           | no                     |
| `drift_check`                                                       | weekly                                                 | no                     |
| `retrain_models`                                                    | weekly/monthly (walk-forward)                          | no                     |
| `reconcile_ledger`                                                  | nightly                                                | no                     |
| `sync_mutual_funds` (holdings, SIPs)                                | daily after login                                      | yes                    |
| `ingest_nav_history` + `compute_mf_metrics`                         | daily / weekly                                         | no                     |
| `refresh_rate_catalog` (candidates → **pending your verification**) | weekly + after quarterly small-savings announcements   | no                     |
| `stale_input_check` (rates, NAVs, IPO data older than N days)       | daily                                                  | no                     |
| `ingest_ipo_calendar` · `snapshot_ipo_subscription`                 | daily · during issue windows                           | no                     |
| `analyse_ipo_document` (RAG + extraction)                           | when an RHP is added                                   | no                     |
| `track_ipo_outcomes`                                                | listing day, +1m, +6m, +1y                             | no                     |
| `rebuild_opportunities` + `score_opportunities`                     | daily after EOD + after rate changes                   | no                     |
| `generate_monthly_plan` + push                                      | 1st of each month                                      | no                     |
| `month_end_review` (actuals vs plan, carry-forward)                 | last trading day + 2 days                              | partly (sync)          |
| `yearly_review` + `generate_yearly_plan`                            | FY end / FY start                                      | no                     |
| `ingest_filings` (results, announcements, shareholding)             | daily                                                  | no                     |
| `parse_document` → `extract_facts`                                  | on new document                                        | no                     |
| `check_theses`                                                      | after new results / shareholding filings               | no                     |
| `score_research_outcomes`                                           | monthly                                                | no                     |

### 6.3 Streams

`domain-events` (outbox relay → consumers) · `ticks` (Stage B: Kite ticker → WS fan-out, alerts, intraday features)

---

### 6.4 Rust ↔ Python message contract

- `contracts/` holds JSON Schemas and sample messages for `tick.v1`, `feature.v1` and `alert_candidate.v1`.
- Rust and Python both run contract tests against the same samples in CI.
- Versioning: additive changes only within a major version; a breaking change means a new major version and a new stream key (`ticks.v2`), with both running during migration.
- Encoding: JSON first; MessagePack only if a benchmark shows it matters (ADR).
- Rust services are stateless stream processors. Durable state lives in Postgres/Redis and is owned by Python.

---

## 7. Stage A Phases (Free Personal Plan)

| Phase | Name                                                              | CORE weeks | Client milestone                  |
| ----- | ----------------------------------------------------------------- | ---------- | --------------------------------- |
| 0     | Foundations & compliance check                                    | 0.5        | —                                 |
| 1     | Market data library & resilience                                  | 1          | —                                 |
| 1.5   | **Rust replay simulator (CLI)**                                   | 1.5        | —                                 |
| 2     | App auth + Kite Session Manager                                   | 1.5        | **W1** login, Kite login flow     |
| 3     | Portfolio sync & analytics                                        | 1.5        | **W2** holdings dashboard         |
| 4     | Price history & market domain                                     | 1          | —                                 |
| 5     | Paper trading engine & ledger                                     | 2          | **W3** paper portfolios           |
| 6     | Event backbone (outbox, streams)                                  | 1          | —                                 |
| 7     | AI: enrichment, RAG, research agent, reports                      | 2.5        | **W4** reports, "why did it move" |
| 8     | ML foundations: features, backtesting engine, baselines           | 1.5        | —                                 |
| 9     | ML model ladder (EOD) + registry + shadow mode                    | 2          | models/signals screen             |
| 9.5   | **Goal planner: yearly targets → monthly plans → actions**        | 2          | **W4.5** goals + monthly plan     |
| 9.6   | **Opportunity explorer: stocks, IPOs, MFs, bonds, FDs, more**     | 2.5        | **W4.6** explorer + IPO screens   |
| 9.7   | **Equity research engine: runs, dossiers, document intelligence** | 3.5        | **W4.7** research screens         |
| 10    | Notifications & client API polish                                 | 0.5        | web push                          |
| 11    | Execution: proposals, risk engine, broker gateway, reconciliation | 2          | **W5** approve/reject trades      |

---

### Phase 0 — Foundations & Compliance Check

**Tasks**

- [ ] (CORE) uv, ruff, `mypy --strict` (marketdata, ai, ml, gateway), pytest, pre-commit
- [ ] (CORE) docker-compose: Postgres + pgvector, Redis, MinIO
- [ ] (CORE) Split settings; secrets via env; field-level encryption key for tokens
- [ ] (CORE) CI: lint → types → tests; OpenAPI schema artifact
- [ ] (CORE) Create a Kite Connect **Personal** app; note redirect URL requirements
- [ ] (CORE) **Email Zerodha compliance** describing the system (single user, personal analysis, storage of own account data, derived features, paper trading). Log in `COMPLIANCE.md`
- [ ] (CORE) ADR-001: Stage A price-data source (evaluate options: official exchange EOD files, unofficial libraries, paid vendors — cost, reliability, terms)
- [ ] (ADV) CI breaking-change check on the OpenAPI schema

**Acceptance:** `make up && make test` green locally and in CI; compliance email sent; ADR-001 accepted.

---

### Phase 1 — Market Data Library & Resilience

**Goal:** framework-free providers that survive flaky external services.

**Logic**

- **Circuit breaker:** CLOSED → (N failures) → OPEN → (cooldown) → HALF_OPEN → (K successes) → CLOSED, (failure) → OPEN
- **Token bucket:** capacity C, refill R/s; per-endpoint buckets matching the provider's documented rate limits
- **Retry:** only timeouts/429/5xx; exponential backoff with full jitter; respect `Retry-After`; total time cap
- **Kite error mapping:** token errors → `SessionExpired` (never retried; triggers the session manager), input errors → `BadRequest` (never retried), network/5xx → retryable

**Tasks**

- [ ] (CORE) Protocols: `EodPriceProvider`, `NewsProvider`, `CorporateActionProvider`, `KiteAccountProvider` (holdings, positions, funds, orders, trades, instruments)
- [ ] (CORE) Implementations: chosen EOD source, RSS news, Kite account provider (using the official Python client or raw HTTP — ADR)
- [ ] (CORE) Your own `@retry`, `@rate_limit`, `CircuitBreaker`; per-endpoint rate limits for Kite
- [ ] (CORE) Error hierarchy incl. `SessionExpired`, `RateLimited`, `BadPayload`, `ProviderUnavailable`
- [ ] (CORE) Market calendar (holidays, special sessions)
- [ ] (CORE) Data quality checks: gaps, zero prices, high < low, duplicates
- [ ] (CORE) Recorded fixtures of real Kite responses (with your personal data scrubbed) for tests
- [ ] (ADV) Second EOD source + failover

**Tests:** retry/backoff with a fake clock · breaker transitions · `SessionExpired` never retried · rate limits respected under concurrency.

**Acceptance:** CLI prints your holdings from Kite (with a token you paste manually) and 5 years of EOD bars for them from the Stage A source.

**Interview questions:** designing clients for third-party APIs · retryable vs non-retryable errors · circuit breakers.

---

### Phase 1.5 — Rust Replay Simulator (CLI)

**Goal:** learn Rust on a small, useful tool. The simulator replays stored bars as a realistic tick stream at N× speed. It drives tests and load tests later (Phases 5, 12, 14) and needs no Kite data.

**Logic**

```
replay --from <date> --to <date> --symbols <file> --speed 60 --sink redis|stdout|file --seed 42
read 1-minute (or daily) bars exported from Postgres (CSV/Parquet)
for each bar synthesise ticks deterministically (seeded): open → high/low (order chosen by seed) → close,
   volume split across ticks; every tick stays within the bar's high/low
seq = per-symbol counter (monotonic); event time scaled by --speed
emit messages matching contracts/tick.v1 (Section 6.4)
backpressure when the sink is slow: --on-full block | drop-oldest | latest-only   (ADR)
Ctrl-C → graceful shutdown: flush, print counts (sent, dropped, lag)
metrics: ticks/sec, lag behind schedule
```

**Tasks**

- [ ] (CORE) Cargo workspace in `rust/`; `clap` CLI; `serde` models generated from / checked against `contracts/`
- [ ] (CORE) Async pipeline with `tokio` and a Redis client; stdout and file sinks for tests
- [ ] (CORE) Deterministic tick synthesis with a seed; three backpressure policies
- [ ] (CORE) Tests: unit + `proptest` (seq strictly increasing per symbol; ticks always inside high/low; same seed → same output)
- [ ] (CORE) `criterion` benchmark; `cargo fmt`, `cargo clippy -D warnings` and tests in CI
- [ ] (CORE) Contract test: Rust output validates against `contracts/` samples; a Python test reads the same stream
- [ ] (ADV) Parquet input; Docker image

**Acceptance:** 1 month × 50 symbols replayed at 60× into Redis; a Python consumer validates every message; benchmark numbers recorded in an ADR.

**Interview questions:** ownership and borrowing in an async pipeline · backpressure strategies · why a shared message contract matters between two languages.

---

### Phase 2 — App Auth + Kite Session Manager

**Goal:** secure access to your app from your devices, and a reliable daily Kite session.

**Logic — app auth with refresh-token rotation:**

```
login: access JWT (10–15 min; claims: user_id, device_id, token_version)
       refresh token R1 (random; store only hash) in new family F
refresh(R):
  row = lookup(hash(R)); missing/expired/revoked → 401
  if row.used_at set:                          # R was already rotated
     within GRACE (≈30 s) and same device → return the child already issued (client retry race)
     else → REVOKE WHOLE FAMILY F, audit "refresh reuse" (likely theft) → 401
  mark used_at = now; issue R2 (parent R1, family F) + new access token
logout: revoke family F      logout-all: token_version += 1 (old access tokens rejected)
```

**Step-up re-authentication:** sensitive endpoints (execution settings, kill switch off, proposal approval) need a short-lived elevated token obtained by re-entering the password or a device-biometric-backed key.

**Logic — Kite session state machine:**

```
                 08:00 reminder push
NO_SESSION ──────────────────────────▶ LOGIN_PENDING
     ▲                                    │ app opens /kite/login-url
     │                                    │ backend stores state nonce, returns Kite login URL
     │                                    ▼
     │                          you log in on Kite (browser redirect)
     │                                    │ Kite redirects → /kite/callback?request_token=..&state=..
     │                                    ▼
     │                 verify nonce (unused, < 5 min old) → exchange request_token
     │                 for access_token (server-side; API secret never leaves server)
     │                 encrypt + store → ACTIVE → emit KiteSessionActivated
     │                                    │
     │      token error from any job ─────┤
     │      or daily expiry time passed   ▼
     └──────────────────────────────── EXPIRED → pause Kite-dependent jobs,
                                                 push "session expired"
exchange failure → FAILED (with reason) → push + allow retry
```

- **Every Kite-dependent job** first checks `KiteSession` state; if not ACTIVE, it skips and records "skipped: no session" (not a failure, no retries).
- **Single-flight:** only one token exchange may run at a time (Redis lock); a second callback with the same request_token is rejected.
- **Never** automate the Kite login itself.

**Tasks**

- [ ] (CORE) App auth: login, refresh rotation with reuse detection + grace window, device sessions, logout-all
- [ ] (CORE) Step-up re-auth for sensitive endpoints
- [ ] (CORE) Web auth: access token in memory only; refresh token in an `HttpOnly; Secure; SameSite=Strict` cookie scoped to the refresh path; CSRF token on refresh/logout; strict CORS; Content-Security-Policy (ADR: cookie vs token-in-storage)
- [ ] (CORE) Kite session state machine, login URL + nonce, callback, token exchange, encryption at rest
- [ ] (CORE) Session guard decorator for Celery tasks (`@requires_kite_session`)
- [ ] (CORE) Morning reminder + expiry notification (wired to push in Phase 10; log for now)
- [ ] (CORE) Audit log for all auth and session events
- [ ] (ADV) Key rotation for the encryption key (re-encrypt stored secrets)

**Tests:** nonce replay rejected · double callback → one exchange · token error in a job → EXPIRED, job skipped not failed · tokens never appear in logs (log-capture test) · refresh reuse → family revoked.

**Acceptance:** full flow works from the web app (desktop or phone browser): reminder → login → ACTIVE → a sync job runs; next morning it's EXPIRED automatically.

**Interview questions:** OAuth-style redirect flows and CSRF on callbacks · secret storage · designing around a session you can't refresh automatically · step-up authentication.

---

### Phase 3 — Portfolio Sync & Analytics

**Goal:** an accurate mirror of your real account, and analytics you'll actually check.

**Logic — sync as reconciliation, not copying:**

```
sync_account (requires session):
  fetch holdings, positions, funds, orders, trades (rate-limited)
  in ONE transaction:
     upsert BrokerOrder / BrokerTrade by broker ids (idempotent)
     write HoldingSnapshot / PositionSnapshot / FundsSnapshot for as_of
     detect changes vs previous snapshot → emit HoldingsSynced with a diff
  SyncRun records counts, duration, status
partial failure (e.g. holdings OK, orders failed) → whole transaction rolls back; retry later
```

**Analytics (compute in SQL/pandas, verify by hand on a small example):**

| Metric                       | Definition                                     |
| ---------------------------- | ---------------------------------------------- |
| Allocation / sector exposure | value per stock / sector ÷ total               |
| Concentration                | top-N weight; Herfindahl index Σ wᵢ²           |
| Unrealized P&L               | qty × (last − avg)                             |
| Portfolio volatility         | stdev of daily portfolio returns × √252        |
| Max drawdown                 | max peak-to-trough fall of the value series    |
| Correlation matrix           | pairwise daily-return correlations of holdings |
| Beta vs index                | cov(portfolio, index) / var(index)             |
| Contribution to risk         | which holding adds most volatility (ADV)       |
| Money-weighted return (XIRR) | from your trade cash flows (ADV)               |

**Tasks**

- [ ] (CORE) Instrument sync; mapping Kite instruments ↔ `Stock`
- [ ] (CORE) Account sync job with transactional snapshots and change detection
- [ ] (CORE) Analytics service + `/portfolio/analytics` with caching and ETags
- [ ] (CORE) Corporate-action awareness: a split shouldn't look like a −50% loss in history
- [ ] (CORE) `/screens/home` BFF with a fixed query budget
- [ ] (CORE) Mutual fund holdings + SIPs from Coin (read-only Kite MF APIs) and NAV history from a public source; MF included in allocation and analytics
- [ ] (ADV) XIRR and risk contribution

**Tests:** sync twice → identical state · split day → no fake drawdown · analytics match hand-calculated values on a 3-stock fixture.

**Acceptance:** home screen shows correct holdings, P&L, sector exposure and volatility after login.

**Interview questions:** syncing with an external system of record · idempotent upserts · computing portfolio risk.

---

### Phase 4 — Price History & Market Domain

**Goal:** clean, adjusted EOD history for modeling.

**Tasks**

- [ ] (CORE) `Stock`, `TradingDay`, `CorporateAction`, `AdjustmentFactor`, `PriceBar` with constraints
- [ ] (CORE) Idempotent ingestion (upserts) + 5–10 year backfill from the Stage A source (throttled, resumable)
- [ ] (CORE) Split-adjusted series (raw stored untouched + cumulative factors)
- [ ] (CORE) Indicators via SQL window functions; verified against a Python reference
- [ ] (CORE) Data-quality report: missing days vs trading calendar, outliers
- [ ] (ADV) Materialized views for weekly/monthly bars

**Acceptance:** full history loaded; adjusted series continuous across splits; quality report clean or issues explained.

---

### Phase 5 — Paper Trading Engine & Double-Entry Ledger

**Goal:** paper money that is always correct under concurrency, retries and crashes. **One paper portfolio per strategy/model**, so every model's ideas are measured in money, not just hit rate. Fills use **EOD bars** in Stage A and ticks in Stage B.

**Logic — double-entry ledger** (every transaction's entries sum to zero):

```
Accounts per portfolio: CASH_AVAILABLE, CASH_RESERVED      System: SEED, MARKET, FEES
Seed ₹1,00,000:          SEED −100000 | CASH_AVAILABLE +100000
Limit BUY 10 @ 250 (reserve incl. est. costs 5):
                         CASH_AVAILABLE −2505 | CASH_RESERVED +2505
Fill 10 @ 248, costs 5:  CASH_RESERVED −2485 | MARKET +2480 | FEES +5
  release unused:        CASH_RESERVED −20 | CASH_AVAILABLE +20
Cancel / expire:         CASH_RESERVED −(reserved) | CASH_AVAILABLE +(reserved)
Dividend:                MARKET −amount | CASH_AVAILABLE +amount
```

Positions track shares the same way (`qty`, `reserved_qty` for pending SELLs). Buying power = CASH_AVAILABLE.

**Logic — order state machine:**

```
NEW ─validate─▶ OPEN ─partial─▶ PARTIALLY_FILLED ─rest─▶ FILLED
 └─▶ REJECTED    ├─cancel─▶ CANCELLED ◀─cancel remaining─┘
                 └─end of day (DAY tif)─▶ EXPIRED
transition = UPDATE ... WHERE id = .. AND status = <expected>   (0 rows → illegal/concurrent transition)
```

**Logic — average cost & P&L:**

```
BUY:  new_avg = (qty × avg + fill_qty × price) / (qty + fill_qty)
SELL: realized += fill_qty × (price − avg) − costs        (avg unchanged)
unrealized = qty × (last − avg)
```

**Logic — concurrency (implement all three, benchmark, ADR):**

1. Conditional `F()` update: `UPDATE account SET balance = balance − x WHERE id = .. AND balance ≥ x` → 0 rows = insufficient funds
2. `select_for_update()` inside `atomic`
3. Optimistic: `version` column, `UPDATE ... WHERE version = v`, retry on conflict
   **Lock order** (avoid deadlocks): accounts by ascending id → positions → order.

**Fill logic (EOD):**

```
order placed on day D (after close) → eligible from D+1
MARKET:     fill at open(D+1) × (1 ± slippage_bps)
LIMIT BUY:  if low(D+1) ≤ limit → fill at min(open(D+1), limit)
LIMIT SELL: if high(D+1) ≥ limit → fill at max(open(D+1), limit)
STOP SELL:  if low(D+1) ≤ stop → fill at min(open(D+1), stop) × (1 − slippage)   # gap-downs fill worse
costs:      brokerage + STT + exchange charges + GST + stamp duty (config table, ADR on the values)
```

**Tasks**

- [ ] (CORE) Ledger models + one `post_transaction(entries, idempotency_key)` service: asserts Σ = 0, updates cached balances in the same transaction
- [ ] (CORE) Seed, place (with reservation), cancel (release), expire DAY orders at close (calendar-aware)
- [ ] (CORE) Order state machine with guarded transitions
- [ ] (CORE) EOD fill engine (logic above) with partial fills via a volume participation cap
- [ ] (CORE) Realistic Indian cost model as a config table
- [ ] (CORE) Positions, average cost, realized/unrealized P&L; corporate actions (split → qty × r, avg ÷ r; dividend → cash)
- [ ] (CORE) Per-strategy paper portfolios
- [ ] (CORE) Nightly `reconcile_ledger`: Σ all entries = 0; cached balance = Σ entries; positions = Σ fills (reports drift, never auto-fixes)
- [ ] (CORE) The 3 concurrency strategies + benchmark ADR
- [ ] (ADV) Event-sourced orders (append-only events with unique(aggregate_id, version), projections, snapshots, rebuild command)
- [ ] (ADV) Postgres deferred constraint trigger enforcing Σ = 0 per transaction at commit

**Tests**

- Property-based (Hypothesis): random sequences of seeds/orders/fills/cancels → Σ = 0, cash ≥ 0, qty ≥ 0, reserved ≤ balance
- Concurrency (`TransactionTestCase`, real threads/processes): 20 simultaneous BUYs exceeding cash → exactly the affordable number succeed
- Crash mid-fill → nothing partially written; same bar delivered twice → one fill

**Acceptance:** property tests (1,000 examples) and concurrency tests (100 runs) green; nightly reconciliation shows zero drift.

**Pitfalls:** floats; updating balances outside the transaction that writes the entries; `TestCase` for concurrency tests; forgetting to release reservations.

**Interview questions:** wallet/ledger design · double spending · order state machines · modeling transaction costs.

---

### Phase 6 — Event Backbone

**Goal:** side effects (notifications, projections, proposals, reports) that are never lost and never applied twice.

**Logic — transactional outbox (solves the dual-write problem):**

```
in the SAME DB transaction as the business change: INSERT INTO outbox(event_id, type, payload, ...)
relay loop:
  BEGIN
  rows = SELECT ... FROM outbox WHERE published_at IS NULL
         ORDER BY created_at LIMIT 100 FOR UPDATE SKIP LOCKED
  XADD domain-events for each row
  UPDATE outbox SET published_at = now() WHERE id IN rows
  COMMIT
crash after XADD, before COMMIT → re-published → AT-LEAST-ONCE → consumers must dedupe
```

**Logic — idempotent consumer (inbox):**

```
XREADGROUP → for each message:
  BEGIN
    INSERT INTO inbox(event_id, consumer) ON CONFLICT DO NOTHING
    conflict → already processed → skip
    else → apply DB side effects in this transaction
  COMMIT → XACK
crashed member's pending messages → claimed by another (XAUTOCLAIM) → inbox dedupes
fails N times → dead-letter stream + alert
```

**Logic — distributed lock with fencing token** (e.g., one research run per day, one ticker leader):

```
token = INCR fence:<name>;  SET lock:<name> <token> NX PX <ttl>
writes: UPDATE ... WHERE key = .. AND fencing_token ≤ token   (stale holders are rejected by the DB)
```

**Tasks**

- [ ] (CORE) Outbox model + `emit()` used inside service-layer transactions; relay with lag metric
- [ ] (CORE) Consumer framework: groups, inbox dedupe, ack-after-commit, retries, dead-letter stream
- [ ] (CORE) Celery queues as bulkheads; `acks_late`; time limits; graceful shutdown; single Beat; calendar-aware schedules
- [ ] (CORE) Fencing-token locks for singleton jobs
- [ ] (ADV) Pending-message reclaimer + dead-letter replay command; resumable backfill framework

**Kite-specific addition:** events that depend on a Kite session (`sync_account` triggers) are **deferred**, not failed, when the session isn't ACTIVE; `KiteSessionActivated` replays deferred work.

**Acceptance:** chaos run (killing relay and consumers) → zero lost, zero duplicated side effects.

---

### Phase 7 — AI: Enrichment, RAG, Research Agent, Reports

**Goal:** AI that works on **your holdings and watchlist**: enriched news, cited answers, a morning brief and an evening report, all within a budget. Concepts: learning file Part 3.

**Tasks**

- [ ] (CORE) Budgeted `LLMClient` (timeouts, retries, circuit breaker, fallback model, daily budget guard, cost logging)
- [ ] (CORE) News enrichment with validated structured output; ticker validation; injection defense; 30-article golden set
- [ ] (CORE) RAG: hybrid search, filters (ticker, time window, published-before cutoff), citations, refusal on weak evidence; 20-question golden set
- [ ] (CORE) Research agent (hand-written loop first): tools = price history, indicators, **portfolio context** (your weight, P&L, concentration), news search, **model signals** (Phase 9 onward); step/token caps; lookahead guard
- [ ] (CORE) Evening report: per holding (call, confidence, rationale, sources, risk flags), portfolio-level summary (concentration warnings, biggest risks), JSON for the app + Excel via presigned URL
- [ ] (CORE) Morning brief (after Kite login): overnight news on your holdings, today's events, pending proposals
- [ ] (ADV) LangGraph version with checkpointing; ADR comparing it with the hand-written loop
- [ ] (ADV) Use Kite MCP as a reference: compare its tool design with yours

**Acceptance:** golden-set metrics recorded; report and morning brief generated within N1/N2 and within budget.

---

### Phase 8 — ML Foundations: Features, Backtesting Engine, Baselines

**Goal:** infrastructure that makes it **hard to fool yourself**.

**Logic — point-in-time features:**

```
every feature row has as_of = the moment its inputs were knowable
  EOD features for day D: as_of = D 15:30 IST + ingestion delay
  news sentiment: as_of = article.published_at (not fetched_at, if fetched later... decide in ADR)
  targets (labels) for day D: return from close(D) to close(D+1) — NEVER used as a feature
training/inference only reads rows with as_of ≤ prediction time
```

**Logic — walk-forward backtest:**

```
for each fold k:
   train window:  [start_k, end_k]
   embargo:       skip E days after end_k (labels overlapping test data are dropped = purging)
   test window:   [end_k + E, end_k + E + T]
   fit on train → predict test → simulate trades with the cost model → record metrics
slide forward, repeat; final HOLD-OUT period is touched exactly once, at the very end
```

**Features to start with**

| Group      | Examples                                            |
| ---------- | --------------------------------------------------- |
| Returns    | 1/5/20/60-day returns, gap (open vs prev close)     |
| Trend      | price vs 20/50/200 SMA, SMA slopes                  |
| Volatility | 20-day realized vol, ATR, high-low range            |
| Volume     | volume z-score vs 20-day mean, turnover             |
| Relative   | return vs index, vs sector                          |
| Calendar   | day of week, days to month end, results season flag |
| News       | daily sentiment mean/count per stock (from Phase 7) |

**Tasks**

- [ ] (CORE) Feature pipeline (pure Python in `ml/`, scheduled via Celery) writing `FeatureRow` with `as_of`
- [ ] (CORE) Label builder (forward returns, direction buckets, forward volatility)
- [ ] (CORE) Walk-forward backtesting engine with purging/embargo, cost model, position sizing, equity curve
- [ ] (CORE) Baselines as strategies: buy-and-hold index, buy-and-hold your current portfolio, momentum, mean reversion, always-HOLD
- [ ] (CORE) Metrics: CAGR, volatility, Sharpe, Sortino, max drawdown, hit rate, turnover, cost drag
- [ ] (CORE) **Leakage tests:** shuffle-labels test (a model trained on shuffled labels must score ≈ chance), "future-feature" test (a feature built with tomorrow's data must be rejected by the pipeline)
- [ ] (ADV, Rust) After a Python benchmark, port the backtest hot loop to a Rust kernel via PyO3/maturin; results equal within tolerance (property test); speed-up recorded in an ADR
- [ ] (ADV) Bootstrap confidence intervals for Sharpe and hit rate; deflated Sharpe idea for multiple testing (read about it, write an ADR)

**Acceptance:** baselines backtested over the full history with costs; leakage tests in CI.

**Interview questions:** data leakage · walk-forward validation · why random train/test splits are wrong for time series · backtest overfitting.

---

### Phase 9 — ML Model Ladder (EOD) + Registry + Shadow Mode

**Goal:** several models, each measured against baselines, promoted only on evidence.

**Model ladder**

| Level | Model                                                                       | Target                                 | Why                                                                        |
| ----- | --------------------------------------------------------------------------- | -------------------------------------- | -------------------------------------------------------------------------- |
| 1     | GARCH(1,1)                                                                  | Next-day / next-week **volatility**    | Volatility clusters, so it's genuinely forecastable; feeds position sizing |
| 2     | Logistic regression                                                         | Direction (up/down beyond a threshold) | Simple, interpretable benchmark for ML                                     |
| 3     | Gradient boosting (LightGBM)                                                | Direction / return bucket              | Strong tabular model; learn feature importance (SHAP)                      |
| 4     | Anomaly detection (rolling z-scores → isolation forest)                     | Unusual price/volume behaviour         | **Most useful daily**: "something is happening in X"                       |
| 5     | Regime detection (hidden Markov model on returns/vol)                       | Calm vs turbulent market               | Adjust exposure and alert thresholds                                       |
| 6     | Small finance sentiment model vs your LLM                                   | News sentiment                         | Cost/accuracy trade-off, offline inference                                 |
| 7     | Portfolio models: volatility targeting, risk parity, correlation clustering | Position sizes, diversification        | Directly improves your real portfolio decisions                            |
| 8     | Ensemble: models score → agent explains                                     | Final proposal + reasoning             | The AI-engineer showcase                                                   |

**Model lifecycle**

```
TRAINED ──(backtest beats baselines after costs, leakage tests pass)──▶ SHADOW
SHADOW  ──(≥ N weeks live shadow; live metrics within tolerance of backtest)──▶ ACTIVE
ACTIVE  ──(drift report: performance below threshold for M weeks)──▶ RETIRED
only ACTIVE models may generate TradeProposals; SHADOW models only write Signals + paper trades
```

**Drift monitoring**

- Feature drift: population stability index (PSI) of each feature, live vs training window
- Performance drift: rolling live hit rate / Sharpe vs backtest expectation
- Calibration drift: predicted probability buckets vs actual frequencies

**Tasks**

- [ ] (CORE) Model registry (`ModelVersion`, artifacts in S3/MinIO, params, metrics, status transitions with audit)
- [ ] (CORE) Levels 1–4 trained, backtested, registered
- [ ] (CORE) Daily inference job → `Signal` rows → per-model paper portfolio trades
- [ ] (CORE) Shadow mode + promotion rules as code (not manual judgement)
- [ ] (CORE) Weekly drift report
- [ ] (CORE) Signals and model metrics exposed to the app
- [ ] (ADV, deferred until after Stage B) Levels 5–8 — the Phase 9.7 research engine is the stronger AI showcase
- [ ] (ADV) Scheduled walk-forward retraining with automatic comparison against the current ACTIVE version

**Acceptance:** at least one model in SHADOW with live tracking; a written comparison of every model vs baselines, after costs, with intervals.

**Interview questions:** model lifecycle and registries · shadow deployments · drift detection · why volatility is more predictable than direction.

---

### Phase 9.5 — Goal Planner: Yearly Targets → Monthly Plans

**Goal:** turn "what do I want" into "what do I do this month", and check it every month and every year.
Questions it answers:

1. "I want **₹X/month of income** someday. How much do I need, through which options, and how long will it take?"
2. "I have **₹40k to invest this month**. How do I split it across my goals?"
3. "Am I **on track this year**? What changed, and what should I adjust?"

It is a **planner and calculator for me**, not an advice service for others, and it never invents a number: every rate and return assumption has a source and a date.

**Goal hierarchy**

```
Life goals (long horizon)          e.g. ₹15k/month income · bike in 3 yrs · emergency fund
   └── Yearly targets (per FY)     e.g. invest ₹4.8L this year · emergency fund complete by June
         └── Monthly plans         e.g. Dec: ₹40k → ₹10k emergency · ₹8k bike · ₹22k long-term
               └── Actions         e.g. "SIP ₹15k index fund (Coin)", "₹7k ETF (approve proposal)",
                                        "FD ₹10k (bank)", "IPO X: decide by Thu (Kite, UPI)"
```

**Logic — goal maths**

```
monthly-income goal:  annual_need = target × 12
   per option:  corpus = annual_need / net_yield(option)          (after tax, from the catalog)
   inflation-aware: corpus = annual_need / SWR                     (income that grows with inflation)
lump-sum goal (amount by date):  required SIP with lump sum L already invested, monthly rate r, n months:
   SIP = (T − L·(1+r)^n) / ( ((1+r)^n − 1)/r · (1+r) )
   run for conservative / base / optimistic return assumptions (versioned `Assumption` rows)
feasibility: required_return = (T / current)^(1/months) − 1 → compared with historical return distributions
   if no allowed option can plausibly reach it → say so, show what would have to change (date, target, budget)
```

**Logic — monthly budget waterfall** ("I have ₹B this month")

```
1. emergency fund below policy months? → fill it first (liquid options) up to the policy share of B
2. for each active goal ordered by (priority, target date): need_i = required SIP (base scenario)
3. allocate B down the list; if B < Σ need_i → SHORTFALL report with options:
      extend date by k months · reduce target to ₹Y · raise monthly budget by ₹Z (all computed)
4. leftover → default long-term wealth goal
5. each goal's amount → horizon bucket → instruments (Phase 9.6 explorer picks within the bucket):
      ≤ 1 yr: liquid fund / short FD / T-bill        1–3 yrs: FD ladder / short-duration debt / RBI bonds
      3–5 yrs: hybrid mix (equity capped by policy)   5+ yrs: equity index core + satellite (stocks/ETFs/IPOs ≤ policy cap)
6. output: action list with channel per action (Kite API proposal / Kite app / Coin / bank / post office / RBI Retail Direct)
```

**Logic — yearly plan → 12 monthly plans**

```
yearly plan = Σ goal targets for the FY + planned events:
   step-up SIP month (e.g. +10% in April) · rebalancing check (quarterly) · FD/bond maturities
   · known one-off inflows (bonus) · tax-year-end review (Feb–Mar)
generate 12 MonthlyPlan rows (immutable once the month starts; re-plans create new versions)
month start (1st):  generate actions + push "this month's plan"
month end:          actual = synced (Kite holdings/orders, Coin MF/SIPs) + manual entries (FD, post office, RBI Retail Direct)
                    variance = actual − planned per goal → carry forward or absorb (policy setting)
                    re-plan only if variance or rate changes exceed a threshold
year end:           yearly review report: goals progress, returns (XIRR), allocation drift, what to change next year
```

**Logic — income-goal options table and best mix** (kept from v3)

```
per eligible option: net yield → corpus needed; flags: payout frequency, caps (e.g. scheme limits),
   per-bank insurance limit, lock-in, capital at risk, inflation protection
best mix = linear programme: minimise Σ amount_i
   s.t. Σ amount_i·net_yield_i ≥ annual_need · amount_i ≤ limit_i · equity share ≤ policy max
        · liquid share ≥ policy min · banned/ineligible options = 0
show binding constraints and sensitivity to rates ±1%
```

**Tasks**

- [ ] (CORE) `InvestmentPolicy` (versioned; re-auth to change): target split, max per stock/issuer/bank, satellite cap (stocks + IPOs), emergency-fund months, banned instruments, tax slab, carry-forward rule
- [ ] (CORE) `Goal` with priority, horizon and kind; `Assumption` versions (inflation, returns per asset class, SWR)
- [ ] (CORE) Tax module (versioned new-regime config, per-instrument treatment)
- [ ] (CORE) Goal maths: SIP solver (3 scenarios), income-goal corpus table, feasibility check
- [ ] (CORE) Monthly budget waterfall with shortfall options
- [ ] (CORE) Yearly plan → 12 `MonthlyPlan`s → `PlannedAction`s with channels
- [ ] (CORE) Month-end review: actuals (sync + manual entry), variance, carry-forward; month-start push
- [ ] (CORE) Yearly review report (progress, XIRR, drift, step-up suggestion)
- [ ] (CORE) Plans immutable and reproducible (store policy, assumption and rate versions used)
- [ ] (ADV) LP optimiser for the income-goal best mix with binding-constraint explanation
- [ ] (ADV) Historical bootstrap / Monte Carlo for equity goal success probability (`ml` queue)
- [ ] (ADV, Rust) Monte Carlo kernel in Rust via PyO3, compared with the vectorised NumPy version
- [ ] (ADV) FD/bond ladder builder for monthly cash flow
- [ ] (ADV) AI agent explains a plan in plain language, using only the plan's numbers (any new number fails validation)

**Tests**

- Unit: SIP formula vs spreadsheet; corpus = need/yield; tax per slab; waterfall on hand-made budgets
- Property-based: SIP falls as horizon grows; corpus falls as yield rises; waterfall never allocates more than B; emergency fund always first when below target
- Reproducibility: same inputs + versions → identical plan
- Month-end: missed month + carry-forward → next month's plan includes the gap (or not, per policy)

**Acceptance**

- Your policy and 3 real goals entered; this month's plan generated from your real budget with an action list
- A full simulated year (12 month-ends with some missed months) produces correct variances and a yearly review

---

### Phase 9.6 — Opportunity Explorer: Stocks, IPOs, Mutual Funds, Bonds, FDs and More

**Goal:** explore **all** the realistic options for a goal side by side, with the same yardstick, and show why each one fits or doesn't. The explorer never gives one "best" answer without the alternatives.

**Asset universe and channels**

| Category                        | Examples                                                        | Data source (decide in ADRs)                     | How you act                                                       | System role                                                                                    |
| ------------------------------- | --------------------------------------------------------------- | ------------------------------------------------ | ----------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Stocks                          | Your watchlist + screened universe                              | Stage A EOD source, Kite (Stage B)               | **Kite API proposal** (Phase 11)                                  | Screen, ML signals, agent research                                                             |
| ETFs                            | Index, gold, liquid ETFs                                        | Same as stocks                                   | Kite API proposal                                                 | Tracking error, cost, liquidity                                                                |
| IPOs (mainboard)                | Current and upcoming issues                                     | Exchange IPO pages, offer documents (RHP)        | **Manual in the Kite app/web with UPI** (no Kite Connect IPO API) | Calendar, RHP analysis, subscription tracking, allotment odds, decision card, outcome tracking |
| IPOs (SME)                      | —                                                               | Same                                             | Manual                                                            | Flagged high risk; blocked unless the policy allows                                            |
| Mutual funds                    | Index, flexi-cap, debt, hybrid, liquid, arbitrage               | Public NAV source, fund factsheets               | **Manual in Coin** (API is read-only)                             | Cost, rolling returns, overlap, category fit                                                   |
| Government bonds                | T-bills, dated G-secs, SDLs                                     | RBI Retail Direct (manual)                       | **Manual in RBI Retail Direct** (T-bill auto-bid available)       | Yield, maturity matching, ladder                                                               |
| RBI Floating Rate Savings Bonds | —                                                               | RBI                                              | Manual (bank/agent)                                               | Rate tracking, half-yearly payout                                                              |
| Corporate bonds / NCDs          | Rated issues                                                    | Exchange listings, rating agencies               | Manual (bond platforms/exchange)                                  | Rating, spread over G-sec, concentration cap                                                   |
| FDs                             | Big banks, small finance banks                                  | Bank rate pages                                  | Manual (bank)                                                     | Rates, ladder, per-bank insurance limit                                                        |
| Small savings                   | PPF, NSC, MIS, KVP (eligible ones only)                         | Ministry of Finance / National Savings Institute | Manual (post office/bank)                                         | Rates, lock-ins, caps                                                                          |
| REITs / InvITs                  | Listed trusts                                                   | Exchange, trust disclosures                      | Kite API proposal                                                 | Distribution yield history, price risk                                                         |
| Gold                            | Gold ETFs/funds; SGBs **secondary market only** (no new issues) | Exchange                                         | Kite API / Coin                                                   | Allocation share, tax caveats                                                                  |
| Blocked by default              | F&O, leverage, crypto, unregulated "digital gold", P2P lending  | —                                                | —                                                                 | Shown only as "blocked by your policy" with the reason                                         |

**Logic — one yardstick for everything**

```
for each opportunity o: normalised attributes
   expected return RANGE (from history, not a point estimate) · volatility · max drawdown
   · liquidity (days to cash) · lock-in · payout frequency · tax treatment → post-tax yield/return
   · minimum amount · credit/issuer risk tier · concentration impact on MY portfolio
   · effort (manual steps) · data freshness (as_of of every input)
goal fit(o, goal):
   hard filters first: policy bans, eligibility, horizon < lock-in, risk tier > goal's max → excluded (with reason)
   soft score: horizon match, liquidity need, risk budget, cost, diversification benefit, post-tax return
ranking: top 3–5 per goal + "why not" for strong-looking excluded options
explainability: show each attribute's contribution to the score
```

**Logic — IPO module**

```
ingest issue: dates, price band, lot size, issue size, fresh issue vs offer-for-sale %, category, listing date
offer document (RHP PDF) → chunk + embed (Phase 7 RAG) → structured extraction (validated schema):
   business summary · use of proceeds · 3-year revenue/profit/margin/debt trend · key risks
   · promoter holding after issue · valuation vs listed peers (P/E, P/B)
subscription snapshots by category (retail / QIB / NII) during the issue window
allotment odds (retail, oversubscribed, min-lot applications) ≈ 1 / retail subscription multiple (approximation, explained)
decision card: APPLY / SKIP / WATCH with reasons, capital blocked by the UPI mandate, opportunity cost,
   and a policy check (satellite cap, max per issue)
outcome tracking for every IPO (applied or not): listing-day return, 1m / 6m / 1y vs index
   → after N IPOs, evaluate YOUR IPO rules vs "apply to all" and "apply to none" baselines
grey-market premium: unofficial and unreliable → not used in scoring
```

**Logic — mutual fund evaluation**

```
per scheme (direct plans): expense ratio · category · rolling 3y/5y returns vs benchmark · downside capture
   · tracking difference (index funds) · AUM · exit load · portfolio overlap with funds/stocks you already hold
category fit by goal horizon; prefer fewer funds with low overlap
```

**Logic — fixed income explorer**

```
FDs/small savings/RBI bonds/G-secs/T-bills/NCDs on one table: post-tax yield, payout frequency, lock-in, caps, credit risk
maturity matching: choose instruments whose maturity ≤ goal date (no forced early exit)
ladder builder: staggered maturities to produce monthly/quarterly cash flow
```

**Tasks**

- [ ] (CORE) Opportunity model + normalised attribute pipeline per category; hard filters + soft scoring + explanations
- [ ] (CORE) Explorer endpoint per goal: ranked options, alternatives, "why not", data freshness
- [ ] (CORE) Mutual fund metrics (cost, rolling returns, overlap) from NAV history + your holdings
- [ ] (CORE) Fixed-income table (FDs, small savings, RBI bonds, T-bills/G-secs/SDLs, NCDs) from the rate catalog
- [ ] (CORE) IPO calendar ingestion + subscription snapshots + decision card + reminders (push before close)
- [ ] (CORE) IPO outcome tracking and rule evaluation vs baselines
- [ ] (CORE) Channel-aware action list: API proposals for stocks/ETFs/REITs; manual checklists for IPO/MF/FD/bonds; "mark done" + auto-detect via sync where possible
- [ ] (ADV) RHP analysis with RAG + validated structured extraction (AI showcase)
- [ ] (ADV) Listing-gain model vs baseline (expect weak results — evaluate honestly)
- [ ] (ADV) Corporate bond/NCD module with rating changes as alerts

**Tests**

- Policy-banned and ineligible options never appear in rankings (property test over random policies)
- Lock-in longer than goal horizon → excluded with the right reason
- Score explanations sum to the total score
- IPO allotment-odds function on hand-made subscription data; outcome tracking uses only post-listing prices
- Every number on an opportunity card has an `as_of`; stale inputs are flagged

**Acceptance**

- For each of your goals: a ranked comparison across at least 5 categories with reasons and data dates
- One real IPO evaluated end to end (decision card → your manual decision → outcome tracked)

**Pitfalls:** comparing pre-tax with post-tax numbers; point estimates instead of ranges; recommending by past returns only; IPO hype (listing-day gains aren't the whole story); hiding the manual steps; letting the LLM generate numbers.

**Interview questions:** designing a scoring/ranking system with explanations · rules engine vs ML · data provenance and freshness · building one model over heterogeneous data sources · RAG over long PDFs with validated extraction.

---

### Phase 9.7 — Equity Research Engine: Research Runs, Dossiers & Document Intelligence

**Goal:** answer "I have ₹X for the **stock part** of goal G. Is anything worth buying right now?" the way an analyst would: screen → shortlist → dossier → compare → report. **Code computes every number, and every claim carries a citation.** "No attractive opportunity right now" is a valid, first-class result.

**Entry rule:** a research run starts from a goal and the planner's satellite allocation (Phase 9.5). If the planner says the money belongs in the core (index fund), the run says so and stops, unless I override it (the override is logged).

**Logic — the pipeline** (a LangGraph workflow; only steps 3, 6 and part of 7 use an LLM)

```
RUN(goal, amount, horizon, max risk tier, scope: stocks | MF/ETF | both, optional sectors, optional notes)
1. SCREEN (SQL, deterministic): universe → policy filters + criteria (profitability, debt, cash flow,
   valuation band, liquidity, market cap) → shortlist 10–20, each with pass/fail reasons
2. GATHER (deterministic): for shortlisted companies fetch/refresh annual report, quarterly results,
   investor presentation, earnings-call transcript, shareholding pattern, announcements
   → cached per (company, document) and reused across runs
3. EXTRACT (LLM, validated): section-aware parsing → structured facts with page references
   → numeric cross-checks against structured fundamentals → mismatches flagged, never silently fixed
4. ANALYSE (deterministic): growth, margins, ROE/ROCE, debt/equity, free cash flow, cash conversion;
   red flags (promoter pledging, receivables growing faster than revenue, cash flow far below profit,
   repeated equity dilution, auditor changes); valuation (multiples vs own history and peers;
   DCF with explicit assumptions → bull / base / bear)
5. PORTFOLIO FIT (deterministic, Phase 3): sector exposure, overlap with my funds, correlation,
   concentration after buying, policy caps
6. SYNTHESISE (LLM): thesis, risks, invalidation conditions, BUY / WATCH / AVOID research label
   — may only reference facts and numbers produced in steps 1–5
7. VALIDATE (mostly deterministic): every number traces to a calculation or a cited source;
   every source date ≤ run as_of; citations exist; LLM check that each cited passage supports its claim;
   missing data listed
8. REPORT: candidates, comparison, scenarios, allocation options within policy, "why not" for rejected,
   confidence + missing data, sources — or NO_OPPORTUNITY with reasons
runs are resumable (checkpoint per stage) and show progress + cost so far
```

**Logic — valuation assumptions with provenance**

```
each DCF assumption (revenue growth per year, margin, discount rate, terminal growth) stores:
   value · source = MINE | SUGGESTED (by the LLM, with citation) | POLICY_DEFAULT
suggested assumptions are inactive until I accept them; the report shows the source of each one
sensitivity table: value across discount rate ±2% × growth ±3%; never a single "target price"
```

**Logic — thesis monitoring and research scorecard**

```
each BUY/WATCH thesis stores invalidation rules as structured conditions, e.g.
   debt_to_equity > 1.0 · operating margin down 3 quarters in a row · promoter pledge > 10%
on every new quarterly result / shareholding filing → recompute metrics → evaluate rules
   → THESIS_AT_RISK alert with the evidence
scorecard: every past run's labels vs what happened at 3 / 6 / 12 months, vs the index and vs my AVOID picks;
   confidence calibration; NO_OPPORTUNITY runs scored too (what did the index do instead?)
```

**Data sources and point-in-time rules**

- Exchange filings first (results, announcements, annual reports, shareholding patterns) and company investor pages. Secondary aggregators only if their terms allow automated use (ADR).
- Structured fundamentals source decided in an ADR (exchange filings vs a licensed provider).
- Documents stored in object storage with company, financial year/quarter, type, **publication date** and content hash. As-reported values are kept; restatements become new versions.
- A run with `as_of = D` may only use documents published before D (same lookahead guard as Phase 8).

**Cost controls:** shortlist before fetching documents · extract only the needed sections · cache extractions per (company, document, prompt version) · per-run budget · cost shown live.

**Screens (client milestone W4.7)**

| Screen                       | What it shows                                                                                                                                                                    |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Research workspace           | Start from a goal (pre-filled from the planner), amount, scope, horizon, risk, optional sectors and notes                                                                        |
| Run progress                 | Stages (screened → gathered → extracted → analysed → compared → report) with counts, status and cost so far                                                                      |
| Opportunity discovery        | Screening criteria, "N companies → shortlist of 12", pass/fail reasons per company                                                                                               |
| Company dossier              | Business, revenue/profit trends, balance sheet, cash flow, governance (pledging, holding changes), peers, valuation history, latest developments — a source chip on every number |
| Document intelligence        | Extracted facts with page links, changes since the previous report, flagged mismatches                                                                                           |
| Comparison                   | Shortlisted companies side by side: growth, ROE/ROCE, P/E, P/B, debt/equity, FCF, valuation range, risk, and why one ranks above another                                         |
| Decision report              | "Why not" and "what would change my mind" first; then thesis, labels, scenarios, assumptions with sources, risks, invalidation conditions, confidence, missing data, sources     |
| Research history & scorecard | Every run, its labels, and what happened afterwards                                                                                                                              |

**Tasks**

- [ ] (CORE) `DeepResearchRun` with a stage state machine, checkpoints, budget and live progress
- [ ] (CORE) Screener over structured fundamentals with pass/fail reasons
- [ ] (CORE) Document registry, fetchers and cache (shared with the Phase 9.6 IPO offer documents)
- [ ] (CORE) PDF parsing with page references and tables; validated extraction for headline P&L, balance-sheet and cash-flow items plus key qualitative sections
- [ ] (CORE) Ratio and red-flag engine (deterministic, tested on hand-calculated statements)
- [ ] (CORE) Valuation: multiples + DCF with assumption provenance + sensitivity table
- [ ] (CORE) Portfolio-fit step reusing Phase 3 analytics
- [ ] (CORE) Synthesis restricted to known facts/numbers; validator that rejects any untraceable number
- [ ] (CORE) Report (JSON for the app + PDF/Excel export), `NO_OPPORTUNITY` path, research history
- [ ] (CORE) Thesis invalidation rules, monitoring on new filings, `THESIS_AT_RISK` notifications
- [ ] (CORE) Research scorecard (labels vs outcomes, calibration)
- [ ] (ADV) Earnings-call analysis: guidance and tone changes vs the previous quarter
- [ ] (ADV) Contradiction detection across reports and presentations
- [ ] (ADV) Mutual fund / ETF dossiers (factsheet- and portfolio-based)
- [ ] (ADV) Automatic peer selection

**Tests**

- Property: every number in a generated report traces to a calculation or a citation; an injected invented number fails validation
- Point-in-time: a document published after `as_of` is never used
- Ratio engine and red flags vs hand-made statements; DCF matches a spreadsheet
- Screener with nothing passing → `NO_OPPORTUNITY` with reasons
- A synthetic bad quarter triggers the right invalidation rule

**Acceptance:** one real run on your satellite budget, end to end: ≥5 shortlisted companies, ≥2 dossiers with cited facts, a comparison and a report (or `NO_OPPORTUNITY` with reasons); one simulated thesis-at-risk alert.

**Pitfalls:** the LLM doing maths; summarising secondary websites instead of filings; false precision in DCFs; ignoring publication dates; processing whole documents when one section is needed; treating a research label as a trade instruction.

**Interview questions:** designing an LLM pipeline whose output is auditable · workflows vs agents · citations and grounding · point-in-time data · evaluating research quality over time.

---

### Phase 10 — Notifications & Client API Polish

**Tasks**

- [ ] (CORE) Web push: service worker, VAPID keys, subscription registration and cleanup; in-app notification centre (works even when push is blocked); preferences; quiet hours
- [ ] (CORE) Notification types: Kite login reminder, session expired, trade proposal (actionable), order update, anomaly, report ready, morning brief
- [ ] (CORE) Dedupe key per (event, device); expired-subscription cleanup; links to the right screen; notification tags so newer ones replace older ones
- [ ] (CORE) Idempotency middleware, Redis Lua token-bucket rate limiter (atomic), ETags/`304`, app-version gate (`426`)

**Logic — idempotency middleware** (browsers and phones retry on flaky networks):

```
POST with Idempotency-Key K:
  h = hash(method, path, body)
  INSERT IdempotencyRecord(K, h, IN_PROGRESS) ON CONFLICT DO NOTHING
  inserted → run handler → store status + body → DONE → return
  else: hash differs → 422 · IN_PROGRESS → 409 · DONE → replay stored response
records expire after 24 h
```

- [ ] (ADV) Actionable notifications (approve/reject from the notification, still requiring re-auth in the app)
- [ ] (Later, RN port) Mobile push via FCM/APNs using the same notification pipeline

**Acceptance:** each notification type arrives once (web push or notification centre) and opens the right screen.

---

### Phase 11 — Execution: Proposals, Risk Engine, Broker Gateway, Reconciliation

**Goal:** the safest possible path from "model idea" to "real order", where you always have the final say.

**Execution modes**

| Mode              | Behaviour                                                                                                                              |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| **OFF** (default) | Proposals are created and logged; nothing is sent                                                                                      |
| **SHADOW**        | Proposals are "executed" against the paper engine at the time you would have approved them; tracks what real execution would have done |
| **CONFIRM**       | After your approval (with re-auth), the gateway places a real order, subject to the risk engine                                        |

**Gate to enable CONFIRM (write it into an ADR and code):**

- The source model has been ACTIVE for ≥ __ weeks and beats baselines after costs
- Hard limits configured: max order value ₹**, max daily loss ₹**, max orders/day __, allowed symbols list
- Kill switch tested
- Order reconciliation tested against the paper engine and a sandbox drill

**Logic — proposal lifecycle:**

```
PROPOSED (expires in X min) ──approve (re-auth)──▶ APPROVED ──gateway──▶ SUBMITTED
     │                                   │                           ├─ ACKED → track via reconciliation
     ├──reject──▶ REJECTED               └─ risk check fails ─▶ REJECTED (reason)
     └──timeout──▶ EXPIRED                                       └─ UNKNOWN → reconciliation decides
```

**Logic — pre-trade risk engine (runs at approval AND again right before sending):**

```
reject if: kill_switch ON · mode ≠ CONFIRM · symbol not allowed · order value > max
           · today's realized+unrealized loss ≥ max daily loss · orders today ≥ max
           · insufficient funds (from latest FundsSnapshot, and it's < N min old)
           · duplicate: an open/recent order exists for the same proposal or same symbol/side
           · price sanity: limit price outside ±X% of last known price
           · market closed / outside session (calendar)
```

**Logic — broker gateway (on the static-IP VPS) and "did my order go through?":**

```
place(proposal):
   tag = short unique client id derived from proposal id      (stored BEFORE sending)
   ExecutionAttempt(tag, request, outcome=PENDING) committed
   send order with tag, timeout T
   response OK   → outcome=ACKED, store broker_order_id
   response 4xx  → outcome=REJECTED (never retry automatically)
   timeout / network error → outcome=UNKNOWN   ← the dangerous case
NEVER blindly retry an UNKNOWN placement (risk of a duplicate real order)
reconcile_orders (every 30 s):
   for UNKNOWN attempts: fetch today's order book, look for the tag
      found     → link broker_order_id, outcome=ACKED
      not found after N checks over M minutes → outcome=NOT_PLACED → push "order not placed, retry?"
                  (a retry creates a NEW proposal approval, never an automatic resend)
   for ACKED orders: poll status (or consume postback/order-update stream if available)
      update BrokerOrder, emit BrokerOrderUpdated → push on fill/reject/cancel
```

**Logic — kill switch:**

```
kill_switch ON → (1) block all new placements immediately (checked in risk engine + gateway)
                 (2) optionally cancel all open orders placed by the system (by tag prefix)
                 (3) push confirmation; audit entry
```

**GTT stop-losses:** after a confirmed buy fills, propose a GTT stop-loss (sized from the volatility model); you confirm; gateway creates it; reconciliation tracks GTT state.

**Tasks**

- [ ] (CORE) `ExecutionSettings`, modes, audited changes, step-up auth
- [ ] (CORE) Proposal engine (from ACTIVE model signals + manual ideas) with expiry
- [ ] (CORE) Risk engine with every check above, unit-tested individually
- [ ] (CORE) Gateway service on a static-IP VPS (separate deployable, mTLS or signed requests from the main backend, allow-list of callers)
- [ ] (CORE) Tag-based placement, UNKNOWN handling, reconciliation job
- [ ] (CORE) Kill switch (API + app button)
- [ ] (CORE) SHADOW mode end-to-end for ≥ __ weeks before any CONFIRM order
- [ ] (CORE) Real order drill: one tiny order in CONFIRM mode, full lifecycle observed and documented in `RUNBOOK.md`
- [ ] (ADV) GTT stop-loss proposals and tracking
- [ ] (ADV) Order postbacks (if available on your plan) as a faster path, with polling as the safety net

**Tests:** every risk rule · timeout during placement → UNKNOWN → reconciled correctly in both outcomes (found / not found) using a fake broker · double-approval click → one order · kill switch blocks a placement already in flight · gateway rejects calls without a valid signature.

**Acceptance:** fault-injection suite (timeouts, duplicate approvals, gateway restarts) produces **zero duplicate orders and zero orders with unknown final state**.

**Interview questions:** "the payment request timed out — did it go through?" · idempotent external side effects · pre-trade risk checks · kill switches · human-in-the-loop AI systems.

---

## 8. Stage B Phases (₹500/month Connect Plan)

Upgrade only after Stage A CORE is done. Re-check Kite terms and your compliance answer first.

| Phase | Name                                                           | CORE weeks | Client                      |
| ----- | -------------------------------------------------------------- | ---------- | --------------------------- |
| 12    | Live data: Rust real-time engine, WebSocket to the app, alerts | 3          | **W6** live prices + alerts |
| 13    | Intraday ML + historical candles                               | 1.5        | intraday signals            |
| 14    | Reliability & operations                                       | 2          | —                           |

### Phase 12 — Live Data, WebSockets & Alerts

**Logic — one upstream connection, fan-out downstream:**

```
ticker service — implemented in Rust (`rust/realtime-engine`), single process, leader-elected via Redis lock with fencing:
   connect to Kite WebSocket with today's access token (requires ACTIVE session)
   subscribe instrument tokens = holdings ∪ watchlist (within Kite's per-connection limits)
   on tick: XADD ticks {token, ltp, volume, ts, seq=INCR seq:<token>}
   on disconnect: reconnect with backoff + jitter; resubscribe
   on KiteSessionExpired: stop cleanly; on KiteSessionActivated: start
   universe changes (HoldingsSynced / watchlist edit) → diff subscribe/unsubscribe
downstream: ws-fanout consumer → Channels groups per symbol ("sym.<token>")
   WS auth: POST /realtime/ticket (JWT) → single-use ticket (~30 s, consumed with GETDEL)
   conflation: per connection keep only the latest price per symbol, send ≤ 1 update/symbol/s
   slow client whose buffer stays full → disconnect (client resumes)
   resume: client sends {symbol: last_seq}; if still in the recent buffer → send missed/latest,
           else → snapshot (latest quote + seq); client drops any seq ≤ last_seq
   reconnect: exponential backoff + jitter (avoid reconnect storms after deploys)
```

**Alerts engine:** sorted thresholds per symbol + bisect, crossing detection (previous vs current), cooldown, hysteresis re-arm, dedupe key; plus **anomaly alerts** from a streaming version of the Phase 9 anomaly model (rolling z-scores updated per tick).

**Storage:** follow the compliance answer (`COMPLIANCE.md`). Default until confirmed: ticks live only in a trimmed Redis stream; only derived features/signals are persisted.

**Tasks**

- [ ] (CORE) Upgrade to Connect; ticker service with leader election, reconnect, dynamic subscriptions
- [ ] (CORE) Replay mode (historical bars replayed as ticks) for tests and load tests
- [ ] (CORE) **Rust real-time engine**: Kite WebSocket client, binary tick parsing per Kite's documented packet format, per-symbol seq, reconnect with backoff, dynamic subscriptions, leader lock with fencing, streaming features (rolling z-score, VWAP) and alert-candidate detection → Redis Streams per `contracts/`; reuses the Phase 1.5 crates and replay mode for tests
- [ ] (CORE) Python side: WS gateway to the app with tickets, conflation, resume, heartbeats; alert rules CRUD, cooldown/dedupe state, notifications
- [ ] (CORE) Alerts CRUD + engine (price crossings + anomalies) → push
- [ ] (CORE) Paper fill engine switches from EOD bars to ticks for market-hours orders
- [ ] (ADV) Two ticker instances with leader election and failover drill

**Acceptance:** live prices in the app within N5; alerts fire once per crossing in a replayed volatile day; ticker survives session expiry and network drops.

### Phase 13 — Intraday ML + Historical Candles

- [ ] (CORE) Historical candles via Kite for features within the storage policy (e.g., compute features, discard raw)
- [ ] (CORE) Intraday features (opening range, VWAP distance, intraday volatility) — point-in-time correct
- [ ] (CORE) Re-run the Phase 8/9 pipeline for intraday horizons; same baselines, same promotion rules
- [ ] (ADV) PyTorch sequence model (LSTM / temporal CNN / small Transformer); compare honestly with LightGBM
- [ ] (ADV) Regime-aware ensemble

### Phase 14 — Reliability & Operations

- [ ] (CORE) Metrics: API RED, queue depth, outbox lag, consumer lag, Kite session state, sync freshness, model drift, LLM spend, gateway outcomes
- [ ] (CORE) Tracing across API → Celery → gateway → Kite, and API → LLM
- [ ] (CORE) SLOs with burn-rate alerts (e.g., "sync freshness < 10 min during market hours 99% of the time")
- [ ] (CORE) Failure drills in `RUNBOOK.md`: Kite down · session expired mid-day · gateway VPS down · Redis down · DB restart · LLM down · ticker disconnect storm
- [ ] (CORE) Backups + restore drill; measured RPO/RTO
- [ ] (CORE) Security review: OWASP API Top 10, secrets handling, gateway exposure, audit completeness
- [ ] (ADV) Load test the WS path with replay mode; read replica + read-your-writes; PgBouncer; Kubernetes deploy

---

## 9. Client Track — Web First, Then React Native

### 9.1 Web app (Stage A)

**Stack:** React + TypeScript with Vite, TanStack Query (server state), React Router, a table library for comparison screens, a charting library, and PWA support (installable on your phone, web push). Next.js isn't needed: there's no SEO and no server rendering requirement (ADR).
**Shared code for the later port:** `packages/api-client` (types + client generated from the OpenAPI schema) and the data-fetching hooks are written so React Native can reuse them.

| Milestone | After phase | Screens                                                                                                                                        | Backend behaviour exercised                                                        |
| --------- | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| **W1**    | 2           | Login, **Kite login flow** (redirect → callback), session status banner, devices/sessions                                                      | Nonce-protected callback, cookie refresh + CSRF, single-flight refresh, re-auth    |
| **W2**    | 3           | Home (holdings, P&L, allocation, risk), holding detail, history charts                                                                         | BFF endpoint, ETags, caching                                                       |
| **W3**    | 5           | Paper portfolios per strategy, manual paper trade                                                                                              | Idempotency keys, problem-details errors                                           |
| **W4**    | 7–9         | Morning brief, evening report (in-app + Excel), "why did it move?", models & signals                                                           | Presigned URLs, quotas                                                             |
| **W4.5**  | 9.5         | Goals, yearly plan, **this month's plan with action checklist**, month-end review, income-goal calculator                                      | Immutable plans, versioned policy, manual "mark done" with idempotency keys        |
| **W4.6**  | 9.6         | Explorer per goal (ranked cards with reasons and data dates), IPO list + decision cards, MF compare, fixed-income table                        | Explanations, stale-data badges, reminders before IPO close                        |
| **W4.7**  | 9.7         | Research workspace, run progress, discovery, company dossier, document intelligence, comparison, decision report, research history & scorecard | Long-running jobs with live progress, citations, assumption provenance             |
| **W5**    | 11          | **Trade proposals: approve/reject with risk summary**, execution settings, **kill switch**, real orders                                        | Step-up auth, idempotent approvals, reconciliation states (UNKNOWN shown honestly) |
| **W6**    | 12          | Live prices, alerts                                                                                                                            | WS tickets, resume, conflation                                                     |
| **W7**    | 10          | Notification centre, web push opt-in, preferences                                                                                              | Subscriptions, dedupe                                                              |
| **W8**    | 14          | Responsive pass for phone browsers, PWA install, performance budget                                                                            | Payload sizes, caching headers                                                     |

**Web client rules:** access token only in memory; refresh via the HttpOnly cookie; nothing secret in localStorage; strict CSP (no inline scripts); money parsed as decimals (never JS floats for money); every state-changing request carries an `Idempotency-Key`; never show an order as placed until the backend says ACKED; kill switch reachable in two clicks from every screen.

### 9.2 React Native port (after Stage A)

| Milestone | What's new compared with web                                                                                                      |
| --------- | --------------------------------------------------------------------------------------------------------------------------------- |
| **N1**    | App shell reusing `packages/api-client` and hooks; refresh token in secure storage; app-version gate (`426`)                      |
| **N2**    | Mobile push (FCM/APNs) on the existing notification pipeline; deep links into screens                                             |
| **N3**    | Biometrics for step-up re-auth; offline cache with "last updated" labels; nothing financial queued offline                        |
| **N4**    | Mobile layouts for the heavy screens (dossier and comparison as swipeable cards); WebSocket handling across background/foreground |

**Acceptance for the port:** airplane mode mid-order → retry → exactly one order; app killed during a token refresh → still logged in, no family revocation.

---

## 10. ML Methodology & Eval Rules

| Rule                                        | Why                                              |
| ------------------------------------------- | ------------------------------------------------ |
| Point-in-time features (`as_of`) only       | Prevents lookahead                               |
| Walk-forward with purging + embargo         | Prevents leakage through overlapping labels      |
| Final hold-out used once                    | Prevents tuning on the test set                  |
| Costs always included                       | Most "profitable" strategies die after costs     |
| Compare against ≥ 3 baselines               | Proves the model adds value                      |
| Report intervals, not just point estimates  | Small samples lie                                |
| Count how many strategies you tried         | Multiple testing makes some look good by chance  |
| Shadow before ACTIVE; ACTIVE before CONFIRM | Live performance often differs from the backtest |

**Fill in before the first backtest:**

| Item                          | Definition                    |
| ----------------------------- | ----------------------------- |
| Primary metric                | __ (e.g., Sharpe after costs) |
| Direction "correct" threshold | ±__%                          |
| Hold-out period               | __ to __                      |
| Minimum live shadow period    | __ weeks                      |
| Promotion criteria            | __                            |
| Retirement criteria           | __                            |

---

## 11. Risks & Mitigations

| Risk                                          | Mitigation                                                                                                |
| --------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Violating Kite terms                          | `COMPLIANCE.md`, written answer before storing Kite data, single user, no public display                  |
| Duplicate or unknown real orders              | Tags, UNKNOWN state, reconciliation, never auto-retry placement                                           |
| Losing real money                             | OFF by default, gate to CONFIRM, hard limits, kill switch, human approval                                 |
| Session expires mid-day                       | State machine, job guards, notification to re-login                                                       |
| Static IP / VPS cost or downtime              | Only the gateway needs it; execution degrades to "proposals only"                                         |
| Backtest overfitting                          | Walk-forward, hold-out, baselines, multiple-testing awareness                                             |
| LLM cost                                      | Budget guard, per-stock compute, caching                                                                  |
| Token/secret leaks                            | Encryption at rest, log scrubbing tests, step-up auth                                                     |
| Scope creep                                   | CORE/ADV, phase gates, `IDEAS.md`, interview from Phase 5                                                 |
| Stale or wrong rates in plans                 | Source + date on every rate, manual verification, stale-rate flags                                        |
| Planner output treated as professional advice | Single user, assumptions shown, "not advice" banner; I decide and act manually for MF/FD/bonds/IPOs       |
| IPO hype / chasing listing gains              | Decision cards with fundamentals and valuation, satellite cap, outcome tracking vs baselines              |
| Research engine scope explosion               | Shortlist cap, CORE limited to headline statements, transcripts/contradictions are ADV                    |
| Two languages = two toolchains                | Rust only in 3 bounded components; shared contract tests; Python owns all state                           |
| Web app exposed on the internet               | Private login, strict CSP/CORS, cookie + CSRF design, rate limits, security review in Phase 14            |
| Too many options → paralysis                  | Top 3–5 per goal, defaults to the core (index) option, monthly action list instead of open-ended browsing |

---

## 12. Interview Mapping

| Question                                                       | Where you built the answer                         |
| -------------------------------------------------------------- | -------------------------------------------------- |
| Design a payment system / "did the payment go through?"        | Phase 11 gateway + reconciliation; Phase 5 ledger  |
| Design auth for a web app and a mobile app (cookies vs tokens) | Phase 2, RN port                                   |
| Integrate with a third-party API you don't control             | Phases 1–3 (rate limits, sessions, reconciliation) |
| Exactly-once side effects                                      | Phase 6 outbox/inbox, Phase 11 tags                |
| Design a stock ticker / live updates                           | Phase 12                                           |
| Design an alerting system                                      | Phase 12                                           |
| How do you deploy and monitor ML models?                       | Phase 9 registry, shadow mode, drift               |
| How do you avoid data leakage?                                 | Phase 8                                            |
| Human-in-the-loop AI                                           | Phase 11 proposals + approvals                     |
| Design a rules engine / versioned configuration                | Phase 9.5 policy, catalog, plans                   |
| Optimisation under constraints                                 | Phase 9.5 LP mix                                   |
| Design a ranking/recommendation system with explanations       | Phase 9.6 explorer                                 |
| RAG over long documents with validated extraction              | Phase 9.6 IPO offer documents                      |
| Scheduled planning with versioned, reproducible outputs        | Phase 9.5 yearly/monthly plans                     |
| Design an auditable LLM research pipeline with citations       | Phase 9.7                                          |
| When and how to introduce a second language (Rust)             | Phases 1.5, 12 (benchmarks + contract tests)       |
| Backpressure in streaming systems                              | Phase 1.5 replay, Phase 12 engine                  |
| How do you know your AI/ML works?                              | Phases 8–9 baselines, intervals                    |
| Tell me about a production incident                            | Phase 14 drills, real Kite session/sync issues     |

---

## 13. Definition of Done · Tracker · ADRs

### 13.1 Definition of done

- [ ] Stage A CORE complete (incl. 1.5 and 9.7); you use the web app daily for ≥ 4 weeks
- [ ] ≥ 3 real research runs in history, at least one scored against what happened
- [ ] ≥ 1 model through SHADOW with a written evaluation vs baselines
- [ ] Execution fault-injection suite green; real order drill documented (only if you chose to enable CONFIRM)
- [ ] Stage B CORE complete
- [ ] README, `COMPLIANCE.md`, ≥ 10 ADRs, `RUNBOOK.md`
- [ ] 10-minute HLD walkthrough rehearsed, including failure modes

### 13.2 Tracker

| Phase                        | Started | CORE done | ADV done | Key learning |
| ---------------------------- | ------- | --------- | -------- | ------------ |
| 0 Foundations & compliance   |         | ☐         | ☐        |              |
| 1 Market data library        |         | ☐         | ☐        |              |
| 1.5 Rust replay simulator    |         | ☐         | ☐        |              |
| 2 Auth + Kite session        |         | ☐         | ☐        |              |
| 3 Portfolio sync & analytics |         | ☐         | ☐        |              |
| 4 Price history              |         | ☐         | ☐        |              |
| 5 Paper engine & ledger      |         | ☐         | ☐        |              |
| 6 Event backbone             |         | ☐         | ☐        |              |
| 7 AI layer                   |         | ☐         | ☐        |              |
| 8 ML foundations             |         | ☐         | ☐        |              |
| 9 Model ladder               |         | ☐         | ☐        |              |
| 9.5 Goal planner             |         | ☐         | ☐        |              |
| 9.6 Opportunity explorer     |         | ☐         | ☐        |              |
| 9.7 Equity research engine   |         | ☐         | ☐        |              |
| 10 Notifications             |         | ☐         | ☐        |              |
| 11 Execution                 |         | ☐         | ☐        |              |
| 12 Live data (B)             |         | ☐         | ☐        |              |
| 13 Intraday ML (B)           |         | ☐         | ☐        |              |
| 14 Reliability (B)           |         | ☐         | ☐        |              |
| W1–W8 Web client             |         | ☐         | —        |              |
| N1–N4 React Native port      |         | ☐         | —        |              |

### 13.3 ADRs to write

1. Stage A EOD price source
2. Official Kite client vs raw HTTP
3. Kite token storage and encryption
4. What Kite data is stored, per compliance answer
5. Ledger: cached vs computed balances
6. Paper concurrency strategy (with benchmarks)
7. Outbox + Redis Streams vs Celery-only
8. Feature `as_of` rules (esp. news timestamps)
9. Backtest design: fold sizes, embargo, cost model values
10. Model promotion and retirement criteria
11. Execution gate and risk limits
12. Gateway placement: static-IP VPS design and trust between services
13. Rate sources and verification workflow for the instrument catalog
14. Tax treatment per instrument type (versioned config) and floats vs `Decimal` in planner maths
15. Planner objective: minimum corpus vs maximum safety
16. Data sources per asset class (IPOs, NAVs, bonds, FDs) and scraping/terms
17. Opportunity scoring: attributes, weights, hard vs soft constraints
18. Carry-forward and re-plan thresholds for monthly plans
19. Web-first client: Vite SPA vs Next.js; PWA and web push
20. Web auth: HttpOnly refresh cookie + CSRF vs tokens in browser storage
21. Fundamentals and filings data sources for the research engine
22. DCF assumption provenance: who sets assumptions, and how suggestions are accepted
23. Rust boundary and message contract (JSON vs MessagePack, versioning)
24. Replay simulator backpressure policy
25. When to port Python code to a Rust kernel (benchmark threshold)

### 13.4 ADR template

```
## ADR-00X: <title>
Date:            Status: proposed | accepted | superseded by ADR-00Y
Context:         problem, constraints (numbers, budget, compliance)
Options:         1. … pros/cons   2. … pros/cons
Decision:        what we chose
Consequences:    what gets easier/harder; when to revisit
```

---

## 14. Learning Track: Personal Finance for Builders

**Why:** you can't build (or judge) a finance planner without understanding the money concepts underneath. Each module ends with a **"Build it"** exercise that becomes part of the codebase, and a **"Use it"** step on your own finances.

**Rule:** read → explain it in your own words in `notes/finance/<module>.md` → build the small calculator → use it on your own numbers.

| #   | Module                                       | Key concepts                                                                                                                           | Build it (feeds phase)                                  | Use it                                                           |
| --- | -------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- | ---------------------------------------------------------------- |
| 1   | **Money basics**                             | Compounding, time value of money, rule of 72, nominal vs real returns, inflation                                                       | `fv()`, `pv()`, `real_return()` with tests (9.5)        | What is ₹15k/month today worth in 10 and 15 years?               |
| 2   | **Safety first**                             | Emergency fund, liquidity, term/health insurance basics, deposit insurance per bank                                                    | Emergency-fund check in the allocation planner (9.5)    | Compute your own emergency-fund target                           |
| 3   | **Asset classes**                            | Equity, debt, gold, real estate (REITs), cash; risk vs return; correlation                                                             | Instrument catalog categories + risk tiers (9.5)        | Map your current holdings to classes                             |
| 4   | **Fixed income**                             | FDs, small savings schemes, RBI bonds, G-secs, yield vs coupon, interest-rate risk, credit risk, duration (intro)                      | Per-option corpus table, ladder builder (9.5)           | Compare 3 options for a 3-year goal                              |
| 5   | **Mutual funds & ETFs**                      | NAV, expense ratio, direct vs regular, index vs active, tracking error, fund overlap, SIP/STP/SWP                                      | MF sync + overlap check (3, 9.5)                        | Check the overlap between your funds                             |
| 6   | **Equity basics**                            | Market cap, diversification, concentration risk, valuation basics, dividends, corporate actions                                        | Concentration + sector exposure analytics (3)           | Find your largest concentration risk                             |
| 7   | **Returns maths**                            | CAGR vs XIRR vs absolute return, volatility, drawdown, Sharpe                                                                          | `xirr()`, drawdown, Sharpe in analytics (3, 8)          | Your real XIRR so far                                            |
| 8   | **Tax (India, new regime)**                  | Slab tax on interest, capital gains (short vs long term) on equity and debt, tax on REIT distributions, TDS                            | Versioned tax module (9.5)                              | Post-tax yield of each option at your slab                       |
| 9   | **Goal planning**                            | Goal-based investing, asset allocation by horizon, rebalancing, SIP maths, step-up SIP                                                 | SIP solver + allocation planner (9.5)                   | Plan one real goal end to end                                    |
| 10  | **Retirement & income maths**                | Safe withdrawal rate, sequence-of-returns risk, bucket strategy, why India's SWR is lower than the US 4%                               | Inflation-aware income view + bootstrap (9.5)           | Corpus needed for ₹15k/month, inflation-adjusted                 |
| 11  | **Behaviour & risk**                         | Loss aversion, recency bias, FOMO, why leverage/F&O blow up accounts, base rates                                                       | Feasibility "reality check" and policy blocks (9.5, 11) | Write your Investment Policy Statement                           |
| 12  | **Markets & regulation**                     | Exchanges, brokers, depositories, SEBI basics, what an investment adviser registration means, algo-trading rules                       | `COMPLIANCE.md`, execution gate (0, 11)                 | Re-read your compliance notes                                    |
| 13  | **IPOs & primary markets**                   | Price band, lot size, fresh issue vs OFS, offer document (RHP) sections, subscription categories, allotment lottery, listing, lock-ins | IPO decision card + outcome tracking (9.6)              | Evaluate one real IPO end to end                                 |
| 14  | **Planning cadence**                         | Yearly targets, monthly budgets, step-up SIPs, rebalancing rules, variance reviews, avoiding over-checking                             | Yearly → monthly plans + reviews (9.5)                  | Run your first month-end review                                  |
| 15  | **Reading financial statements & valuation** | P&L, balance sheet, cash flow, ratios (ROE, ROCE, margins, debt/equity, FCF), red flags, multiples, DCF basics and why it's fragile    | Ratio + red-flag engine, valuation module (9.7)         | Read one annual report's statements and compute 5 ratios by hand |

**Suggested pace:** one module per week alongside the matching phase (modules 1–4 before Phase 9.5 starts; 5–7 alongside Phase 3; 8–11 and 14 during Phase 9.5; 12–13 during Phase 9.6).

**Resources (keep it short):**

- Official sources for rates and rules: RBI, Ministry of Finance / National Savings Institute (small savings), SEBI investor education, AMFI (mutual fund basics and NAVs)
- Zerodha Varsity (free modules on markets, mutual funds and personal finance)
- One book on behaviour, e.g. _The Psychology of Money_ (Morgan Housel)

**Done when:** all 15 notes written in your own words, every "Build it" function tested, your Investment Policy Statement committed, and you can explain to a friend in 2 minutes why "₹15k a month from ₹40k" isn't an investing plan.
