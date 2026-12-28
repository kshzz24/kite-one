# Draft — Rust alignment (Phases 1.5, 8, 9.5, 12; contracts; tooling)

> **Status:** draft for you to merge. Written by Claude in reviewer mode on 2026-12-28. No file other than this one was edited.
> **Inputs:** `PROJECt.md` v5 (Phases 1.5, 8, 9.5, 12, §1.2, §2, §6.4, §11–§13), `Python_Django_AI_Learning.md` Part 6, `CLAUDE.md`. **`Web_React_and_Rust_Backend.md` was not available** (it isn't on this machine), so every item that depends on it is marked *guide: not checked*.
> **Decisions applied:** Rust stays **off Kafka** (your answer). Kafka is the event backbone from Phase 6 (ADR-34). Ticks stay in Redis.
> **How to use:** Part 1 is the gap list. Parts 2–6 are the content to merge. Part 7 lists the new ADRs. Part 8 has the find → replace snippets; each find string was checked to occur exactly once in its target file.
> **Verify before building:** crate names and APIs (`tokio`, `redis`, `pyo3`, `maturin`, `secrecy`, `jsonschema`, `criterion`, `proptest`, `cargo-deny`), the Kite WebSocket URL format and packet layout, and the uv/maturin packaging steps. I'm confident about the design. I haven't checked exact APIs and versions.

---

## Part 1 — Gap table

| # | File · section | What's wrong or missing | Proposed fix (where) |
|---|---|---|---|
| G1 | `PROJECt.md` §6.4 | Only `tick.v1`, `feature.v1`, `alert_candidate.v1`. No `control.v1`, so Rust can't learn about subscription changes, alert thresholds or session changes | Add `control.v1` (Part 3) + a config snapshot endpoint |
| G2 | Phase 12 logic | "universe changes (HoldingsSynced / watchlist edit) → diff subscribe" assumes Rust reads domain events. Those are now **Kafka** events (ADR-34), and Rust stays off Kafka | Python **control bridge** consumer: Kafka events → `control.v1` on Redis (Part 5; ADR-37) |
| G3 | Phase 12 | "connect with today's access token" doesn't say how Rust gets a token that is encrypted in Postgres and owned by Python | Internal endpoint with service auth; token in memory only, never logged (Part 5; ADR-36) |
| G4 | Phase 12 + Phase 6 | Fencing is described for DB writes (`WHERE fencing_token ≤ token`). The Rust leader writes to **Redis**, where that pattern doesn't apply | Fenced writes: a Redis Lua script checks the lock value before `XADD`; every message carries `leader_epoch`; consumers drop older epochs (Part 5) |
| G5 | §6.4 vs Phase 12 | "Durable state … owned by Python" vs the engine writing `INCR seq:<token>` to Redis | Order by `(leader_epoch, seq)`, with `seq` a per-symbol counter in memory within the epoch. No per-symbol Redis counters. A short list of **Rust-owned Redis keys** (Part 5; ADR-40) |
| G6 | Phase 12 alerts paragraph | One paragraph mixes Rust detection with Python state (cooldown, hysteresis, dedupe) | Rust: crossings + anomalies → `alert_candidate.v1`. Python: rules, cooldown, re-arm, dedupe, notifications (Part 5) |
| G7 | §6.4, Phases 1.5/12 | Contracts have no fields anywhere. Phase 12's `XADD ticks {token, ltp, volume, ts, seq}` uses an unversioned stream name | Field tables + samples (Part 3); stream keys `ticks.v1`, `features.v1`, `alert_candidates.v1`, `control.v1` |
| G8 | Phase 1.5 vs learning Part 6 | Phase 1.5 CORE needs `tokio` + Redis, but the learning file schedules async (R2) **after** Phase 1.5 (R1 only) | Split Phase 1.5 into R1a / R1b / R1c; move the async half of R2 before R1b (Part 4) |
| G9 | Phase 1.5 | 1.5 weeks (~22 h) is tight for someone new to Rust doing CLI + async + Redis + proptest + criterion + CI | 2 weeks, run as a **parallel track** (it needs no Kite and blocks nothing until Phase 12) (Part 4) |
| G10 | Phases 8, 9.5 (kernels) | No packaging plan: how a maturin wheel gets into the uv app-layout project; `mypy --strict` needs type stubs for the extension; no fallback | Path dependency + `.pyi` stubs + Python fallback behind a flag (Part 6; ADR-39) |
| G11 | Repo / CI / Makefile | No `rust-toolchain.toml`, workspace lints, make targets, CI job, dependency audit, release images. **Windows:** rustup's default MSVC toolchain needs the Visual Studio C++ Build Tools; MSYS make passes only a few env vars, so `cargo` may not be found (the same problem we had with uv) | Rust workflow (Part 2); DevOps setup by me when you start Phase 1.5 |
| G12 | §6.4 | No rule tying binary versions to contract versions | The binary reports the contract versions it supports; the engine refuses a config snapshot that needs a version it doesn't support (Part 2) |
| G13 | Phase 12 | No lifecycle (startup → standby → streaming → draining), no failure drills specific to the engine, no performance targets except N5 | Lifecycle, drills, blank targets (Part 5) |
| G14 | Phase 12 | "Kite WebSocket with today's access token": Kite's WS connection authenticates with the token in the **URL query** (verify in Kite's docs) → logging the connect URL leaks the token | Rule: never log the URL; redact it in errors; test it (Part 5) |
| G15 | Phase 1.5 | Replay ticks and real ticks share a format; nothing stops replay data from being mistaken for real data in a shared Redis | `source: "kite" \| "replay"` in `tick.v1`; consumers in live mode reject `replay` (Part 3) |
| G16 | §13.2 tracker | Only "1.5 Rust replay simulator"; no rows for R1a–c, kernels, or the Rust engine in Phase 12 | New rows (Part 8) |
| G17 | §12 interview mapping | Missing: handing a secret to another service, leader election + fencing for a stream, binary protocol parsing, cross-language contracts | New rows (Part 8) |
| G18 | §13.3 ADRs | 23–25 exist; 26–28 were said to be reserved by the build guide (*guide: not checked*). The Kafka drafts use 29–35 | New Rust ADRs as **36–40**; renumber everything in B5 once the guide question is settled |
| G19 | `CLAUDE.md` Rust checklist | Says "sequence numbers monotonic per symbol" (needs the epoch), and nothing on token secrecy, fenced writes, Kafka/DB access | Updated checklist lines (Part 8) |
| G20 | *guide: not checked* | Crate layout, `control.v1` shape and Makefile targets may already be defined in `Web_React_and_Rust_Backend.md` | Compare in B5 if you find the guide |

---

## Part 2 — Rust development workflow

**Where:** short rules in `PROJECt.md` as a new **§6.5** (snippet S2), and the how-to in `rust/README.md`. The build guide would be the place if it existed. Building the tooling is DevOps, so I'll do it when you start Phase 1.5 and log it in `reviews/devops-log.md`.

**Workspace layout**

```
rust/
├── rust-toolchain.toml          # pinned stable version + rustfmt, clippy
├── Cargo.toml                   # [workspace] members, [workspace.dependencies], [workspace.lints]
├── Cargo.lock                   # committed (we ship binaries)
├── deny.toml                    # cargo-deny: advisories, licences, duplicate/banned crates
├── crates/
│   ├── contracts/               # serde types for tick/feature/alert_candidate/control v1 + schema tests
│   ├── ticksynth/               # deterministic tick synthesis (pure, no I/O)
│   ├── redis-io/                # sinks, fenced XADD (Lua), control stream reader
│   ├── features/                # Welford rolling windows, VWAP (pure)
│   └── kite-ws/                 # binary packet parser + WS client (Phase 12)
├── bins/
│   ├── replay/                  # Phase 1.5 CLI
│   └── realtime-engine/         # Phase 12 service
└── kernels/                     # PyO3 extension(s), built with maturin (Phases 8/9.5 ADV)
```

Pure crates (`ticksynth`, `features`, the parser in `kite-ws`) do no I/O, so they get property tests and fuzzing without mocks. `realtime-engine` reuses `ticksynth` via replay mode.

**Lints and rules (workspace level)**
- `[workspace.lints]`: `unsafe_code = "forbid"` everywhere except `kernels/` (and only if PyO3 needs it); clippy `-D warnings`; selected pedantic lints (e.g. `unwrap_used`, `expect_used` denied outside tests).
- One version of each dependency via `[workspace.dependencies]`.
- Errors: `thiserror` in libraries, `anyhow` in binaries. Logging with `tracing` (JSON in containers).

**Make targets** (MSYS make on Windows: pass `CARGO=...` or put cargo on PATH, same trick as `COMPOSE`)

| Target | Runs |
|---|---|
| `make rust-check` | `cargo fmt --check` · `cargo clippy --workspace --all-targets -- -D warnings` · `cargo test --workspace` |
| `make rust-bench` | `cargo bench` (criterion), saves a named baseline; compare with `--baseline` |
| `make contracts-check` | validate every `contracts/**/samples/valid/*.json` against its schema (and every `invalid/` sample fails), then the Rust and Python contract tests |
| `make rust-images` | release builds + Docker images for `replay` and `realtime-engine` |
| `make kernels` (ADV) | `maturin develop --release` into the uv environment; Python equality tests |
| `make check` | gains `rust-check` and `contracts-check` once `rust/` exists |

**CI** (a new `rust` job in `.github/workflows/ci.yml`, path-filtered to `rust/**` and `contracts/**`)
- toolchain from `rust-toolchain.toml` + a build cache
- `make rust-check`, `make contracts-check`
- Python side: the same contract samples in the Python test suite (already in `make test`)
- **scheduled weekly:** `cargo deny check` (advisories, licences, bans). A new advisory opens an issue instead of failing every PR
- on tags `replay-v*` / `realtime-engine-v*`: release build, Docker image (non-root, distroless or chainguard base), SBOM if cheap
- kernels (ADV): build the wheel, run the Python equality tests against it

**Versioning**
- Binaries use their own semver (`realtime-engine 1.4.0`). Contracts are **major-versioned by name** (`tick.v1`); additive changes don't bump.
- `--version` prints crate version, git SHA and **supported contracts** (e.g. `tick.v1, feature.v1, alert_candidate.v1, control.v1`). The `/healthz` endpoint reports the same.
- The config snapshot (Part 5) lists the contract versions Python expects. The engine **refuses to start streaming** if it doesn't support one, and reports it on health.
- A contract v2 rollout: the engine emits v1 and v2 side by side (two stream keys) until every consumer has moved (Part 3).

**Windows notes (your machine)**
- rustup's default `x86_64-pc-windows-msvc` toolchain needs the Visual Studio C++ Build Tools (the linker). Alternatives: develop inside WSL2 or a dev container. Verify on rustup's install page.
- Docker images build on Linux in any case, so local Windows builds are only for development.

---

## Part 3 — Contracts plan

**Location and layout**

```
contracts/
├── tick/v1/schema.json            + samples/valid/*.json · samples/invalid/*.json
├── feature/v1/…
├── alert_candidate/v1/…
├── control/v1/…
└── events/                        # Python-only domain event schemas (Phase 6, Kafka)
```

**Common rules**
- JSON (UTF-8). Every message has `schema_version` (e.g. `"tick.v1"`).
- **Prices and money are decimal strings** (`"2501.10"`). Dimensionless statistics (z-scores, ratios) are JSON numbers; floats are allowed in statistics, per the checklist.
- Timestamps are RFC 3339 UTC with milliseconds.
- Ordering key `(leader_epoch, seq)`: `leader_epoch` = the fencing token of the leader that produced the message; `seq` = per-symbol counter that restarts at 1 in each epoch. Consumers compare tuples.
- Consumers ignore unknown fields (additive changes); producers never remove or retype a field within v1.
- No secrets in any contract (`control.v1` signals a session change; it never carries a token).

**`tick.v1`** (stream `ticks.v1`, producer: replay / realtime-engine, consumers: ws-fanout, paper fill engine (Stage B), intraday features)

| Field | Type | Notes |
|---|---|---|
| schema_version | string | `"tick.v1"` |
| instrument_token | integer | Kite instrument token |
| ltp | decimal string | last traded price |
| volume | integer | cumulative day volume (as Kite reports it; verify) |
| ohlc | object of decimal strings, optional | day open/high/low/close if the mode provides it |
| exchange_ts | string, optional | exchange timestamp if present |
| received_ts | string | when the engine received the packet |
| leader_epoch | integer | fencing token |
| seq | integer | per symbol, within the epoch |
| source | `"kite"` \| `"replay"` | live-mode consumers reject `replay` |

Sample:
```json
{"schema_version":"tick.v1","instrument_token":408065,"ltp":"1523.45","volume":1834201,
 "received_ts":"2026-12-28T04:15:03.120Z","leader_epoch":42,"seq":1187,"source":"replay"}
```

**`feature.v1`** (stream `features.v1`, producer: realtime-engine, consumers: anomaly alert rules, intraday ML (Phase 13), app)

| Field | Type | Notes |
|---|---|---|
| schema_version, instrument_token, leader_epoch, seq | as above | `seq` = seq of the tick that produced it |
| window | string | e.g. `"5m"` |
| ts | string | event time of the triggering tick |
| vwap | decimal string | |
| vwap_distance_bps | number | |
| return_zscore | number | Welford rolling z-score of 1-minute returns |
| warm | boolean | false until the window has enough data (after every restart) |

**`alert_candidate.v1`** (stream `alert_candidates.v1`, producer: realtime-engine, consumer: Python alerts service)

| Field | Type | Notes |
|---|---|---|
| schema_version, instrument_token, leader_epoch, seq | as above | |
| candidate_id | string | deterministic: hash(rule_id, rule_version, direction, leader_epoch, seq) → Python dedupes on it |
| rule_id, rule_version | string, integer | from the last applied `control.v1` thresholds |
| kind | `"PRICE_CROSS"` \| `"ANOMALY"` | |
| direction | `"UP"` \| `"DOWN"` | |
| threshold, price, prev_price | decimal strings | `threshold` null for anomalies |
| zscore | number, optional | anomalies |
| detected_at | string | |

**`control.v1`** (stream `control.v1`, producer: **Python only** (control bridge + admin), consumer: realtime-engine)

| `type` | Payload | Engine behaviour |
|---|---|---|
| `subscriptions.replace` | `{config_version, instrument_tokens: [int]}` | diff against current → subscribe/unsubscribe within Kite's per-connection limits |
| `thresholds.replace` | `{config_version, rules: [{rule_id, rule_version, instrument_token, kind, threshold?, direction?, zscore_min?}]}` | swap the in-memory threshold table atomically |
| `session.changed` | `{config_version, trading_date, state}` | ACTIVE → fetch the token (ADR-36) and connect; EXPIRED → drain and stop streaming |
| `engine.drain` | `{config_version, reason}` | graceful stop (deploys, kill switch for live data) |

- Every message carries `schema_version: "control.v1"`, `config_version` (monotonic, assigned by Python) and `issued_at`.
- On startup the engine fetches a **config snapshot** from `GET /internal/realtime/config` (service auth). It returns `config_version`, subscriptions, thresholds, session state, expected contract versions, and the `control.v1` stream ID at snapshot time. The engine then reads `control.v1` from that ID and **ignores messages with `config_version ≤` the snapshot's**.
- A gap (the expected stream ID was trimmed away) → re-fetch the snapshot.

**Tests on each side**

| Side | Test |
|---|---|
| Both | every `valid/` sample parses and round-trips; every `invalid/` sample is rejected (`make contracts-check`) |
| Rust | `contracts` crate: serde round-trip of samples; replay output validated against the JSON Schema (property test over seeds); fenced XADD rejects a stale epoch |
| Python | pydantic/jsonschema validation of samples; consumers fed samples; a live-mode consumer rejects `source: "replay"`; the control bridge emits schema-valid `control.v1` for each source event |
| CI | a PR changing `contracts/**` must update samples; ADV: a check that a v1 schema change is additive only (compare with the previous git version) |

**v2 migration**
1. Add `contracts/<name>/v2/` with samples. Write a short ADR on why it's breaking.
2. The engine emits v1 **and** v2 (stream keys `ticks.v1` + `ticks.v2`).
3. Move the consumers one by one; each one's tests use v2 samples.
4. When nothing reads v1 (stream consumer groups show no readers), stop emitting it. Delete the v1 schema only after a release with no v1 consumers.

---

## Part 4 — Phase 1.5 split into milestones

**Recommendation:** 2 CORE weeks instead of 1.5, run as a **parallel track** like the web client. It needs no Kite access and blocks nothing until Phase 12, so it doesn't extend the sequential Stage A timeline. If you'd rather keep it in sequence, Stage A grows by 0.5 week.

| Milestone | Scope | Learning first | Done when |
|---|---|---|---|
| **R1a — CLI + stdout/file sink** (~0.75 wk) | Workspace + toolchain pin; `contracts` crate (`tick.v1`); `ticksynth` (seeded); `clap` CLI; JSONL to stdout/file; **sync Rust only** | Part 6 §6.1 (R1) | same seed → byte-identical output; proptests pass (seq strictly increasing per symbol; every tick within the bar's high/low; volume conserved); every emitted line validates against `tick.v1`; `make rust-check` clean |
| **R1b — Redis sink + backpressure** (~0.75 wk) | `tokio` pipeline; bounded channel; Redis sink (`XADD ticks.v1` with `MAXLEN ~`); `--on-full block \| drop-oldest \| latest-only`; Ctrl-C graceful shutdown; counters (sent, dropped, lag) | Part 6 §6.2, **async half only** (tokio, channels, cancellation, `spawn_blocking`) | 1 day × 50 symbols at 60× into Redis; with an artificially slow consumer: `block` drops nothing and lag grows, `drop-oldest` reports drops, `latest-only` keeps one pending tick per symbol; Ctrl-C flushes and prints counts; a Python consumer validates every message |
| **R1c — Benchmarks + contract tests in CI** (~0.5 wk) | criterion benchmarks (synthesis, serialisation, sink throughput); `make contracts-check` in CI; ADR-24 written with numbers | Part 6 §6.2 benchmarking bullet | **original acceptance:** 1 month × 50 symbols at 60× into Redis, a Python consumer validates every message, benchmark numbers recorded in ADR-24; CI `rust` job green |

ADV (unchanged): Parquet input; Docker image.

---

## Part 5 — Phase 12 real-time engine check

**Modules** (`bins/realtime-engine` on top of the crates)

| Module | Responsibility |
|---|---|
| `leader` | acquire/renew the Redis lock; the fencing token becomes `leader_epoch`; lost lock → stop emitting immediately |
| `session` | fetch the token from the internal endpoint (ADR-36); hold it as a secret type (no `Debug`/`Display`); refetch on `session.changed` |
| `control` | config snapshot + `control.v1` reader; apply subscriptions/thresholds by `config_version` |
| `kite_ws` | connect, heartbeats, binary packet parsing (bounds-checked; fuzzed as ADV), reconnect with backoff + jitter |
| `subscriptions` | diff + apply within Kite's per-connection limits (verify the current limits) |
| `features` | Welford windows + VWAP per symbol, in memory, `warm` flag |
| `alerts` | sorted thresholds per symbol + bisect; crossing = previous vs current price → `alert_candidate.v1` |
| `sinks` | fenced XADD (Lua) to `ticks.v1`, `features.v1`, `alert_candidates.v1`; batching; bounded queue with latest-only per symbol |
| `health` | `/healthz` (state, epoch, contracts, lag), `/metrics` |
| `shutdown` | SIGTERM/Ctrl-C → drain → unsubscribe → close → release lock |

**Lifecycle**

```
STARTING → ACQUIRING_LEADER ──(lock held by another)──→ STANDBY (retry with jitter)
         → LOADING_CONFIG (snapshot; contract versions supported? else UNHEALTHY)
         → WAITING_SESSION (session not ACTIVE → wait for control session.changed)
         → FETCHING_TOKEN → CONNECTING → STREAMING ⇄ RECONNECTING (backoff + jitter, resubscribe)
STREAMING → DRAINING on: SIGTERM · engine.drain · session.changed(EXPIRED) · lock lost (stop emitting FIRST)
DRAINING → flush bounded queues → unsubscribe/close → release lock → STOPPED
```

**Token handoff (ADR-36)**

```
GET /internal/kite/session-token        (internal network only; not routed by the public proxy)
   auth: short-lived service token (HMAC-signed, audience "realtime-engine"), secret from env
   response: {trading_date, state, api_key, access_token, expires_hint}
   audited (AuditLog: actor = realtime-engine); rate-limited; 409 when the session isn't ACTIVE
engine: token held only in memory as a secret type; never in logs, panics, metrics or control messages
   the Kite WS URL contains the token → never log the URL; redact it from connection errors
   (test: force a connection error and assert the token string is absent from logs)
the token never travels through Redis; session.changed only tells the engine to refetch
```

**Fenced writes (G4)**

```
lock:  SET lock:realtime-engine <epoch> NX PX <ttl>   with epoch = INCR fence:realtime-engine
write: EVAL "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('XADD', KEYS[2], …) else return 'FENCED' end"
       → a paused or partitioned old leader can't write after losing the lock
consumers: track the highest leader_epoch seen; drop messages from a lower epoch
batching: one EVAL per batch (pipeline) to keep the round trips down
```

**Rust-owned Redis keys (the complete list).** Everything else in Redis and all of Postgres belong to Python. The engine has **no Postgres credentials and no Kafka access**.
- writes: `lock:realtime-engine`, `fence:realtime-engine` (INCR on acquire), `ticks.v1`, `features.v1`, `alert_candidates.v1`, `realtime:heartbeat` (TTL)
- reads: `control.v1`

**Control bridge (Python, ADR-37):** a Kafka consumer group that turns domain events into `control.v1` messages:
- `HoldingsSynced` and watchlist changes → `subscriptions.replace`
- alert rule changes → `thresholds.replace`
- `KiteSessionActivated` / `KiteSessionExpired` → `session.changed`

It assigns `config_version`, and it's an ORDERED consumer (Phase 6 policy).

**Division of work for alerts**

| Rust (stateless detection) | Python (state + decisions) |
|---|---|
| threshold table from `control.v1` | alert rules CRUD, versions |
| crossing detection (previous vs current price per symbol, in memory) | cooldown, hysteresis re-arm, dedupe by `candidate_id` |
| rolling z-score anomaly candidates | anomaly rules, severity |
| emits `alert_candidate.v1` | notification fan-out (push, in-app), audit |

**Failure drills** (add to `RUNBOOK.md` in Phase 14; run with replay mode in Phase 12)

| Drill | Expected |
|---|---|
| Kite WS drops mid-session | reconnect with backoff + jitter; resubscribe; `seq` continues within the epoch; no duplicate candidates downstream |
| Session expires mid-day | `session.changed(EXPIRED)` → DRAINING → WAITING_SESSION; no reconnect loop against an invalid token |
| Redis down for 60 s | bounded queues fill → latest-only per symbol + dropped counter; no crash loop; resumes when Redis returns |
| Leader lost (pause the process past the TTL) | standby takes over with a higher epoch; the old leader's writes are FENCED; consumers drop the old epoch |
| `control.v1` gap (trimmed) | engine re-fetches the snapshot; no stale thresholds applied |
| Malformed packet | skipped + counted; stream continues |
| Token endpoint down | WAITING_SESSION with backoff; health shows the reason |
| SIGTERM during RECONNECTING | clean stop within the grace period; lock released |

**Performance targets (fill in)**

| ID | Target |
|---|---|
| R-P1 | packet received → `ticks.v1` XADD, p99 < __ ms |
| R-P2 | tick → screen (N5) < __ s |
| R-P3 | symbols subscribed ≥ __ (within Kite's limits) |
| R-P4 | engine memory < __ MB at R-P3 symbols |
| R-P5 | reconnect after a drop < __ s (p95) |
| R-P6 | CPU < __ % of one core at peak tick rate |

**Things that would give the engine durable state (none of these are allowed)**
- writing rolling windows or the threshold table to disk "to warm up faster" (use the `warm` flag instead)
- keeping cooldown or dedupe state in Rust (Python owns it)
- persisting ticks anywhere other than the trimmed `ticks.v1` stream (also a **compliance** issue: no permanent copy of Kite data)
- caching the token in a file or env var after fetching it
- per-symbol `seq` counters in Redis (replaced by `(leader_epoch, seq)`)
- connecting to Postgres or Kafka

---

## Part 6 — Kernels (Phases 8 / 9.5, ADV)

**Benchmark-first rule (ADR-25)**
1. A tested Python reference implementation exists.
2. Profiling (e.g. `py-spy` / cProfile) shows the candidate takes ≥ __ % of the job's runtime.
3. A **vectorised NumPy** version was tried first and measured.
4. Only if the remaining gain on realistic input sizes is ≥ the ADR-25 threshold (e.g. ≥ 5×) **and** the job's runtime actually matters (it blocks a report or a plan) is a Rust kernel written.

**Acceptance for a kernel**
- **Equality:** a property test over random inputs shows the Rust results equal the Python reference within tolerance (`rtol` agreed in the ADR). Same seeds give the same Monte Carlo paths. Money results are converted to `Decimal` at the boundary, never inside the kernel.
- **Honest benchmark:** warm-up, criterion and pytest-benchmark statistics, the **same input sizes**, and **the cost of copying data across the boundary included**. The GIL is released inside the kernel. Compare against vectorised NumPy, never against a Python loop.
- **Packaging (ADR-39):** `rust/kernels/<name>` is a maturin package, installed into the uv project as a path dependency (verify uv's handling of maturin path deps), with `.pyi` stubs so `mypy --strict` passes. The wheel is built in CI.
- **Fallback:** the Python implementation stays. A setting picks the kernel. If the import fails, the code falls back to Python and logs a warning once. The equality test runs both.
- The result is written down whatever it shows. "Rust was 1.3× faster than NumPy, not worth it" is a valid outcome.

---

## Part 7 — New ADRs (for `DECISIONS.md`; status: proposed)

> Numbers 36–40 avoid the 26–28 that may belong to the missing build guide and the Kafka drafts' 29–35. If the guide turns out not to exist, B5 can renumber these to 26–30.

- **ADR-36: Kite token handoff to the real-time engine.** An internal endpoint with a short-lived service token. The token lives only in memory, never goes through Redis, is never logged (including the WS URL), and every fetch is audited. Alternatives considered: the token in `control.v1` (rejected: Redis isn't a secret store), a shared DB read (rejected: Rust would need DB credentials), mTLS (ADV hardening).
- **ADR-37: `control.v1` and the Kafka → Redis control bridge.** Rust stays off Kafka. Python bridges events to `control.v1`, plus a config snapshot endpoint and `config_version`. Why: one broker client in Rust, a small attack surface, and Python owns state.
- **ADR-38: Rust toolchain, CI and release versioning.** Pinned toolchain, workspace lints, path-filtered CI job, weekly cargo-deny, binary semver vs contract major versions, supported contracts reported at startup.
- **ADR-39: PyO3 kernel packaging and fallback.** maturin path dependency, `.pyi` stubs, Python fallback behind a setting, CI wheel build.
- **ADR-40: Tick ordering with `(leader_epoch, seq)`.** Replaces per-symbol Redis `INCR` counters. Fewer Redis round trips, no Rust-owned per-symbol state, and correct ordering across failovers.
- Existing **ADR-23** (Rust boundary and message contract) gains: the four contracts, the Rust-owned keys list, and no Kafka/Postgres access for Rust.

---

## Part 8 — Find → replace snippets

Each find string occurs exactly once in its file. They don't overlap with the 9.7a and Phase 6 Kafka drafts' snippets. The ADR-list snippet uses a different anchor (`### 13.4 ADR template`) so it can be applied in any order.

### `PROJECt.md`

**S1. §6.4: contracts list**
```find PROJECt.md
- `contracts/` holds JSON Schemas and sample messages for `tick.v1`, `feature.v1` and `alert_candidate.v1`.
```
```replace
- `contracts/<name>/v<N>/` holds the JSON Schema and valid/invalid samples for `tick.v1`, `feature.v1`, `alert_candidate.v1` and **`control.v1`** (Python → Rust: subscriptions, thresholds, session changes, drain). Prices are decimal strings; ordering key `(leader_epoch, seq)`; `tick.v1` carries `source: kite | replay`.
```

**S2. §6.4: state ownership + new §6.5**
```find PROJECt.md
- Rust services are stateless stream processors. Durable state lives in Postgres/Redis and is owned by Python.
```
```replace
- Rust services are stateless stream processors. Durable state lives in Postgres/Redis and is owned by Python. Rust owns only: its leader lock and fence keys, its output streams (`ticks.v1`, `features.v1`, `alert_candidates.v1`) and a heartbeat key; it reads `control.v1`. **Rust has no Postgres credentials and never connects to Kafka**: a Python bridge turns Kafka domain events into `control.v1` (ADR-37).
- The Kite access token reaches the engine only through an internal, service-authenticated endpoint; it stays in memory and is never logged (ADR-36).

### 6.5 Rust development workflow

- `rust/` is a Cargo workspace with a pinned `rust-toolchain.toml`, workspace-level lints (`-D warnings`, no `unwrap` on external input, `unsafe` forbidden outside `kernels/`) and a committed `Cargo.lock`.
- `make rust-check` (fmt, clippy, tests) · `make rust-bench` (criterion baselines) · `make contracts-check` (samples vs schemas + both languages' contract tests) · `make rust-images`.
- CI: a path-filtered `rust` job runs `rust-check` and `contracts-check`; `cargo deny` runs weekly; tagged releases build Docker images.
- Binaries are versioned with semver; contracts by major version in the name. Every binary reports its supported contract versions and refuses a config it can't serve (ADR-38).
```

**S3. §2.2: repo structure**
```find PROJECt.md
├── rust/                # replay simulator, compute kernels (PyO3), real-time engine
```
```replace
├── rust/                # Cargo workspace: crates/ (contracts, ticksynth, redis-io, features, kite-ws), bins/ (replay, realtime-engine), kernels/ (PyO3)
```
```find PROJECt.md
├── contracts/           # JSON Schemas + sample messages shared by Rust and Python
```
```replace
├── contracts/           # <name>/v<N>/schema.json + samples: tick, feature, alert_candidate, control (Rust ↔ Python); events/ (Python-only domain events)
```

**S4. §2.1: realtime component**
```find PROJECt.md
**Rust** real-time engine (Kite ticker, features, alert candidates) + Python WS fan-out to the app and alert rules
```
```replace
**Rust** real-time engine (Kite ticker, features, alert candidates; no DB/Kafka access) + Python WS fan-out, alert rules/cooldowns, and the Kafka → `control.v1` bridge
```

**S5. §7 phase table: Phase 1.5**
```find PROJECt.md
| 1.5   | **Rust replay simulator (CLI)**                                   | 1.5        |
```
```replace
| 1.5   | **Rust replay simulator (CLI)**: parallel track, R1a → R1b → R1c  | 2          |
```

**S6. Phase 1.5: tasks and acceptance as milestones**
```find PROJECt.md
- [ ] (CORE) Cargo workspace in `rust/`; `clap` CLI; `serde` models generated from / checked against `contracts/`
- [ ] (CORE) Async pipeline with `tokio` and a Redis client; stdout and file sinks for tests
- [ ] (CORE) Deterministic tick synthesis with a seed; three backpressure policies
- [ ] (CORE) Tests: unit + `proptest` (seq strictly increasing per symbol; ticks always inside high/low; same seed → same output)
- [ ] (CORE) `criterion` benchmark; `cargo fmt`, `cargo clippy -D warnings` and tests in CI
- [ ] (CORE) Contract test: Rust output validates against `contracts/` samples; a Python test reads the same stream
- [ ] (ADV) Parquet input; Docker image

**Acceptance:** 1 month × 50 symbols replayed at 60× into Redis; a Python consumer validates every message; benchmark numbers recorded in an ADR.
```
```replace
Runs as a **parallel track** (needs no Kite; nothing depends on it until Phase 12).

- [ ] (CORE) **R1a — CLI + stdout/file sink** (sync Rust; learning §6.1): workspace + pinned toolchain; `contracts` crate (`tick.v1`); seeded `ticksynth`; `clap`; JSONL sink. *Done when:* same seed → byte-identical output; proptests pass (seq strictly increasing per symbol; ticks inside high/low; volume conserved); every line validates against `tick.v1`; `make rust-check` clean
- [ ] (CORE) **R1b — Redis sink + backpressure** (learning §6.2, async half): `tokio`, bounded channel, `XADD ticks.v1` with `MAXLEN ~`, block / drop-oldest / latest-only, graceful Ctrl-C, counters. *Done when:* 1 day × 50 symbols at 60× into Redis; each policy behaves as specified under a slow consumer; a Python consumer validates every message
- [ ] (CORE) **R1c — Benchmarks + contract tests in CI**: criterion benchmarks; `make contracts-check` and the `rust` CI job green; ADR-24 written with numbers
- [ ] (ADV) Parquet input; Docker image

**Acceptance:** 1 month × 50 symbols replayed at 60× into Redis; a Python consumer validates every message; benchmark numbers recorded in ADR-24; replay ticks carry `source: "replay"`.
```

**S7. Phase 12: token, writes, control**
```find PROJECt.md
   connect to Kite WebSocket with today's access token (requires ACTIVE session)
```
```replace
   fetch today's token from the internal service-authenticated endpoint (memory only; never log the WS URL, it contains the token)
   connect to Kite WebSocket (requires ACTIVE session; lifecycle STARTING → STANDBY | STREAMING ⇄ RECONNECTING → DRAINING)
```
```find PROJECt.md
   on tick: XADD ticks {token, ltp, volume, ts, seq=INCR seq:<token>}
```
```replace
   on tick: fenced XADD ticks.v1 (Lua script checks the lock value) {tick.v1 … leader_epoch, seq per symbol within the epoch}
```
```find PROJECt.md
   universe changes (HoldingsSynced / watchlist edit) → diff subscribe/unsubscribe
```
```replace
   universe, threshold and session changes arrive on control.v1 (Python bridge from Kafka events; Rust never connects to Kafka)
      → diff subscribe/unsubscribe; startup = config snapshot + control.v1 from the snapshot's stream ID
```
```find PROJECt.md
client drops any seq ≤ last_seq
```
```replace
client drops any (leader_epoch, seq) ≤ the last one it saw
```

**S8. Phase 12: alert division**
```find PROJECt.md
**Alerts engine:** sorted thresholds per symbol + bisect, crossing detection (previous vs current), cooldown, hysteresis re-arm, dedupe key;
```
```replace
**Alerts engine (split):** Rust detects: sorted thresholds per symbol + bisect, crossing detection (previous vs current) → `alert_candidate.v1` with a deterministic `candidate_id`. Python decides: rules CRUD, cooldown, hysteresis re-arm, dedupe by `candidate_id`, notifications;
```

**S9. Phase 12: tasks and acceptance**
```find PROJECt.md
- [ ] (ADV) Two ticker instances with leader election and failover drill
```
```replace
- [ ] (CORE) Internal token endpoint with service auth + audit (ADR-36); config snapshot endpoint; Kafka → `control.v1` bridge (ADR-37)
- [ ] (CORE) Fenced Redis writes + `(leader_epoch, seq)` ordering (ADR-40); engine `/healthz` + `/metrics`
- [ ] (CORE) Engine failure drills with replay mode: WS drop, session expiry, Redis down, leader loss, control gap, malformed packet, token endpoint down, SIGTERM while reconnecting
- [ ] (ADV) Two ticker instances with leader election and failover drill
- [ ] (ADV) `cargo fuzz` on the binary packet parser
```
```find PROJECt.md
**Acceptance:** live prices in the app within N5; alerts fire once per crossing in a replayed volatile day; ticker survives session expiry and network drops.
```
```replace
**Acceptance:** live prices in the app within N5; alerts fire once per crossing in a replayed volatile day; ticker survives session expiry and network drops; all engine drills pass; performance targets R-P1–R-P6 filled in and met; restarting the engine loses no durable state (it has none) and never leaks the token into logs.
```

**S10. Phase 8: kernel task**
```find PROJECt.md
port the backtest hot loop to a Rust kernel via PyO3/maturin; results equal within tolerance (property test); speed-up recorded in an ADR
```
```replace
port the backtest hot loop to a Rust kernel via PyO3/maturin, **only if** profiling + a vectorised NumPy attempt still miss the ADR-25 threshold; results equal within tolerance (property test); honest benchmark incl. boundary copy cost; Python fallback kept; `.pyi` stubs (ADR-39)
```

**S11. Phase 9.5: kernel task**
```find PROJECt.md
- [ ] (ADV, Rust) Monte Carlo kernel in Rust via PyO3, compared with the vectorised NumPy version
```
```replace
- [ ] (ADV, Rust) Monte Carlo kernel in Rust via PyO3, compared with the vectorised NumPy version (same seeds → same paths; equality property test; ADR-25 threshold; Python fallback kept)
```

**S12. §11 risks**
```find PROJECt.md
Rust only in 3 bounded components; shared contract tests; Python owns all state
```
```replace
Rust only in 3 bounded components; shared contract tests; Python owns all state; Rust has no DB or Kafka access; pinned toolchain; `contracts-check` in CI
```

**S13. §12 interview mapping**
```find PROJECt.md
| Backpressure in streaming systems
```
```replace
| Hand a secret to another service safely                        | Phase 12 token handoff (ADR-36)                    |
| Leader election and fencing for a streaming service           | Phase 12 engine (fenced Redis writes, epochs)      |
| Parse a binary protocol safely                                 | Phase 12 Kite packet parser (property tests, fuzz) |
| Version a message contract across two languages                | §6.4 contracts, Phases 1.5 and 12                  |
| Backpressure in streaming systems
```

**S14. §13.2 tracker**
```find PROJECt.md
| 1.5 Rust replay simulator    |         | ☐         | ☐        |              |
```
```replace
| 1.5a R1a CLI + stdout sink   |         | ☐         | —        |              |
| 1.5b R1b Redis + backpressure|         | ☐         | —        |              |
| 1.5c R1c Benchmarks + CI     |         | ☐         | ☐        |              |
```
```find PROJECt.md
| 12 Live data (B)             |         | ☐         | ☐        |              |
```
```replace
| 12 Live data (B)             |         | ☐         | ☐        |              |
| 12-R Rust engine drills      |         | ☐         | ☐        |              |
| 8/9.5 Rust kernels (ADV)     |         | —         | ☐        |              |
```

**S15. §13.3 ADR list** (anchored on the next heading, so it's independent of D20/K6)
```find PROJECt.md
### 13.4 ADR template
```
```replace
- ADR-36: Kite token handoff to the real-time engine
- ADR-37: `control.v1` and the Kafka → Redis control bridge (Rust stays off Kafka)
- ADR-38: Rust toolchain, CI and release versioning
- ADR-39: PyO3 kernel packaging and fallback
- ADR-40: Tick ordering with `(leader_epoch, seq)`

### 13.4 ADR template
```

### `Python_Django_AI_Learning.md`

**L1. Part 6 intro**
```find Python_Django_AI_Learning.md
Run R1 alongside Phase 1.5, R2 before any kernel work, R3 before Phase 12.
```
```replace
Run R1 alongside Phase 1.5 R1a; the **async half of R2** (tokio, channels, cancellation, `spawn_blocking`) before R1b; the **PyO3 half of R2** before any kernel work; R3 before Phase 12.
```

**L2. Mapping table**
```find Python_Django_AI_Learning.md
Part 6 — Rust (R1 with Phase 1.5 · R2 before kernels · R3 before Phase 12)
```
```replace
Part 6 — Rust (R1 with 1.5a · R2-async with 1.5b · R2-PyO3 before kernels · R3 before Phase 12)
```

**L3. R1 tooling**
```find Python_Django_AI_Learning.md
- Tooling: `cargo`, workspaces, `cargo fmt`, `cargo clippy -D warnings`, `cargo test`, `proptest`, `criterion`
```
```replace
- Tooling: `cargo`, workspaces, `cargo fmt`, `cargo clippy -D warnings`, `cargo test`, `proptest`, `criterion`
- Project hygiene: `rust-toolchain.toml`, `[workspace.lints]` and `[workspace.dependencies]`, committed `Cargo.lock` for binaries, `cargo deny`; on Windows the MSVC Build Tools (or WSL2)
```

**L4. R2 PyO3**
```find Python_Django_AI_Learning.md
- **PyO3 + maturin:** exposing a Rust function to Python, passing NumPy arrays, releasing the GIL for heavy work, building wheels
```
```replace
- **PyO3 + maturin:** exposing a Rust function to Python, passing NumPy arrays, releasing the GIL for heavy work, building wheels
- Packaging into this project: maturin path dependency in the uv project, `.pyi` stubs for `mypy --strict`, a Python fallback behind a setting
```

**L5. R3 streaming**
```find Python_Django_AI_Learning.md
- Leader election with a Redis lock + fencing token; reconnect storms and jitter
```
```replace
- Leader election with a Redis lock + fencing token; reconnect storms and jitter
- Fenced writes to Redis with a Lua script; ordering by `(leader_epoch, seq)` across failovers
- Secrets in a Rust service: secret wrapper types (no `Debug`/`Display`), never logging URLs that carry tokens, redacting errors
- Service lifecycle as a state machine (standby, streaming, reconnecting, draining) and config snapshots + versioned control messages
```

### `CLAUDE.md` (Rust checklist)

**C1.**
```find CLAUDE.md
- Rust services hold no durable state; sequence numbers monotonic per symbol; property tests for parsers and windows.
```
```replace
- Rust services hold no durable state (no disk caches, no Postgres, no Kafka); ordering by `(leader_epoch, seq)`; writes to Redis are fenced; property tests for parsers and windows.
- The Kite token is held in a secret type, never logged (including the WS URL), never sent through Redis.
```

---

## Open questions for you

1. Phase 1.5 as a **parallel track at 2 weeks** (recommended), or in sequence (+0.5 week to Stage A)?
2. Do you accept ADR-40 (`(leader_epoch, seq)` instead of Redis `INCR` counters)? It changes the resume logic in Phase 12 slightly (the client compares tuples).
3. If you find `Web_React_and_Rust_Backend.md`, put it in the repo, and B5 will compare it against this draft and settle the ADR numbers.
