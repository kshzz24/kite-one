# Draft — Phase 6 on Kafka (Event Backbone)

> **Status:** draft for you to merge. Written by Claude in reviewer mode on 2026-12-28. Nothing in `PROJECt.md`, `CLAUDE.md` or the learning file has been edited.
> **Decision it implements:** ADR-34, accepted 2026-12-28: **Kafka is the event backbone from Phase 6** and supersedes ADR-7 (Redis Streams). ADR-34's text is in `reviews/drafts/project-document-ingestion.md` Part B.
> **Companion draft:** `project-document-ingestion.md` already edits §6.3 (D11), the §7 Phase 6 row (D12b), the §2 diagram's Kafka line (D3) and §11 risks (D16). This draft doesn't repeat those edits.
> **How to use:** Part A replaces the whole Phase 6 section. Part B is one more small ADR. Part C has the find → replace snippets for `PROJECt.md`, `CLAUDE.md` and the learning file. Each find string was checked to occur exactly once.
> **Verify before building:** Kafka config names (`enable.idempotence`, `acks`, `enable.auto.commit`, `max.poll.interval.ms`, `auto.create.topics.enable`…) and the Python client's API, against the current docs of the client you choose in the spike. I'm confident about the concepts. I haven't checked the exact names and defaults of your client version.

---

## Part A — replacement Phase 6 section

Replace everything from `### Phase 6 — Event Backbone` up to (not including) the `---` line before `### Phase 7`.

### Phase 6 — Event Backbone (Kafka)

**Goal:** side effects (notifications, projections, proposals, reports, document stages) that are **never lost and never applied twice**. A Kafka outage must never take the API down: business writes keep working, and events catch up afterwards.

**What runs where after this phase**

| Work | Runtime | Rule of thumb |
|---|---|---|
| "Something happened" → react to it | **Kafka consumer group** | Event-driven, fan-out to several consumers, replayable |
| "It's time to do X" / "do this job now" | **Celery** (+ single Beat) | Scheduled and one-off jobs: sync, ingest, training, reports |
| Live Kite ticks (Stage B) | **Redis stream** (trimmed) | Low latency, short-lived; never Kafka (compliance: retention = stored copy of Kite data) |
| Locks, fencing tokens, rate limits, cache | **Redis** | Unchanged |

**Logic — topics**

```
one topic per bounded context, key = aggregate_id → events of one aggregate stay in order (one partition)
   domain.accounts.v1 · domain.kite_session.v1 · domain.portfolio.v1 · domain.prices.v1 · domain.paper.v1
   domain.execution.v1 · domain.ml.v1 · domain.news.v1 · domain.research.v1 · domain.planner.v1
   domain.documents.v1 (Phase 9.7a) · … (add per phase; the topic list lives in code)
partitions: 3 per topic (enough for 3 consumers per group; ordering is per key, never across keys)
retention: 7 days (replay window). Postgres is the source of truth; Kafka isn't a database
auto topic creation OFF; topics are created from the code-defined list (make target / init step)
envelope (unchanged): event_id · type · aggregate_id · occurred_at · schema_version · payload · trace_id
   also sent as Kafka headers: event_id, type, trace_id (for routing and tracing without parsing)
payloads carry IDs and small facts, never secrets, tokens or whole documents
```

**Logic — transactional outbox → Kafka (solves the dual-write problem)**

```
in the SAME DB transaction as the business change: INSERT INTO outbox(event_id, type, aggregate_id, payload, ...)
relay (exactly ONE active instance: Redis leader lock with a fencing token):
  loop:
    BEGIN
    rows = SELECT ... FROM outbox WHERE published_at IS NULL
           ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED
    for row: produce(topic_for(row.type), key=row.aggregate_id, value=envelope, headers)
    flush and wait for delivery reports
    mark published only the rows whose delivery was confirmed, AND stop at the first failure per
       aggregate (so a later event of that aggregate can't be published before an earlier one)
    UPDATE outbox SET published_at = now() WHERE id IN confirmed
    COMMIT
crash after produce, before COMMIT → the batch is produced again → AT-LEAST-ONCE → consumers must dedupe
idempotent producer (acks=all, idempotence on): removes duplicates caused by the PRODUCER's own retries
   within one session; it does NOT remove duplicates from a relay restart (that's the inbox's job)
why one relay: two relays with SKIP LOCKED can publish two events of the same aggregate out of order
Kafka down → outbox grows, API keeps working, relay lag metric rises → catches up when Kafka is back
published rows deleted after N days by a cleanup job (keep them long enough to debug)
```

**Logic — idempotent consumer (inbox)**

```
one consumer group per consumer (notifications, analytics, proposals, ws-fanout, documents-*, …)
auto-commit OFF
poll → for each message:
  BEGIN
    INSERT INTO inbox(event_id, consumer) ON CONFLICT DO NOTHING
    conflict → already processed → skip
    else → apply DB side effects in this transaction
  COMMIT
  commit the offset            -- only AFTER the DB commit
crash between DB commit and offset commit → message redelivered → inbox skips it
rebalance (a member joins, leaves or misses the poll deadline):
   on partitions revoked → commit offsets of what was processed; on assigned → continue from committed offsets
   long handlers: pause the partition, work in a thread, keep polling, resume → no eviction, no rebalance storm
external side effects (push, HTTP, broker calls) never inside the DB transaction:
   record intent in the transaction, perform after commit with event_id as the idempotency/dedupe key
```

**Logic — failures, retries and ordering**

```
transient error (DB timeout, provider 5xx): retry in place with backoff + jitter, N times
then, per consumer, ONE of two policies (declared in code, reviewed in ADR-35):
   ORDERED consumers (ledger projections, execution, kite_session state):
      block the partition, keep retrying with capped backoff, alert. Never skip ahead:
      a later event of the same aggregate must not be applied before an earlier one
   UNORDERED consumers (notifications, search indexing, document stages):
      move the message to <topic>.retry.<consumer> (not_before header) → re-processed when due
      → after M attempts → <topic>.dlq.<consumer> + alert; the partition keeps flowing
poison message (can't parse / schema invalid): straight to DLQ, never retried
retry/DLQ topics are PER CONSUMER → replaying a fix re-delivers only to the consumer that failed
```

**Logic — schemas**

```
JSON Schemas per event type in contracts/events/ with sample messages; contract tests on both sides
additive changes only within a schema_version; consumers ignore unknown fields
breaking change → new type version (…v2) published alongside v1 until all consumers moved
schema registry: not needed at this scale (ADV at most)
```

**Logic — distributed lock with fencing token** (unchanged; used by the relay, one research run per day, the ticker leader)

```
token = INCR fence:<name>;  SET lock:<name> <token> NX PX <ttl>
writes: UPDATE ... WHERE key = .. AND fencing_token ≤ token   (stale holders are rejected by the DB)
```

**Kite-specific addition:** a consumer whose work needs an ACTIVE Kite session doesn't block its partition while the session is missing. It writes a `DeferredWork` row (in the same transaction as its inbox row) and commits the offset. The `KiteSessionActivated` consumer replays the deferred rows in order.

**Tasks**

- [ ] (CORE) Spike (½ day): choose the Python Kafka client (e.g. confluent-kafka vs aiokafka); record the choice and config defaults in ADR-34
- [ ] (CORE) Kafka (KRaft, single broker) in docker-compose with a healthcheck; topics defined in code (name, partitions, retention); auto-create off; CI service for integration tests
- [ ] (CORE) `EventBus` interface: `emit()` writes to the outbox only; consumer registration; in-memory implementation for unit tests
- [ ] (CORE) Outbox model + `emit()` inside service-layer transactions; single relay with leader lock + fencing; per-aggregate ordering on failures; relay lag metric (age of oldest unpublished row)
- [ ] (CORE) Consumer framework: groups, manual offset commit after DB commit, inbox dedupe, pause/resume for long handlers, per-consumer ORDERED/UNORDERED policy, retry + DLQ topics, consumer lag metric
- [ ] (CORE) Celery for scheduled and one-off jobs only: queues as bulkheads, `acks_late`, time limits, graceful shutdown, single Beat, calendar-aware schedules
- [ ] (CORE) Fencing-token locks for singleton jobs (relay included)
- [ ] (CORE) Kite deferral (`DeferredWork` + replay on `KiteSessionActivated`)
- [ ] (CORE) Outbox cleanup job; event contract samples + tests in `contracts/events/`
- [ ] (ADV) DLQ replay command (per consumer, by time range or event id)
- [ ] (ADV) Rebuild a projection by replaying a topic from the earliest retained offset into a new table, then swap
- [ ] (ADV) Resumable backfill framework

**Tests**

- Dual-write: a business transaction that rolls back produces no event
- Relay crash after produce, before its DB commit → the event appears twice on the topic → each consumer applies it once
- Consumer crash after the DB commit, before the offset commit → redelivery → skipped by the inbox
- Rebalance mid-processing (add a second consumer to the group during a run) → no lost and no duplicated side effects
- Per-aggregate order: events 1, 2, 3 of one aggregate, with event 2's first delivery failing → an ORDERED consumer applies 1, 2, 3 in order
- Poison message → DLQ immediately; transient failure → retry topic → success; M failures → DLQ + alert; other messages keep flowing (UNORDERED)
- Kafka stopped: API writes still succeed, outbox grows, relay lag metric rises; Kafka restarted → everything delivered exactly once in effect
- Second relay instance can't publish while the first holds the lock (fencing token rejects the stale holder)
- Kite deferral: event arrives with no session → deferred and offset committed; session activates → work runs once
- Contract: every sample event validates against its schema; a consumer ignores an unknown field

**Acceptance:** a chaos run while events flow: kill the relay, kill consumers, **restart the Kafka broker** mid-run. Then:
- zero lost events: every outbox row is consumed by every subscribed consumer, verified by counts
- zero duplicated side effects
- per-aggregate order preserved for ORDERED consumers
- the API kept answering throughout

**Pitfalls:**
- committing offsets before the DB commit, or leaving auto-commit on
- relying on the idempotent producer for end-to-end exactly-once
- two relays publishing out of order
- retry topics on a consumer that needs order
- long handlers missing the poll deadline (rebalance storms)
- external calls inside DB transactions
- putting Kite ticks, secrets or big payloads in Kafka
- using Kafka as the source of truth
- auto-created topics with default settings
- no lag metrics (you can't see a stuck consumer)

**Interview questions:**
- Explain the dual-write problem and the transactional outbox.
- What do "at-least-once" and "exactly-once" mean with Kafka and a database?
- How does Kafka keep ordering, and how do retries break it?
- What happens during a consumer-group rebalance?
- Kafka vs Redis Streams vs a task queue: when would you pick each?
- How do you replay events to rebuild a read model?

---

## Part B — one more ADR (for `DECISIONS.md`; status: proposed)

> Number: ADR-35 (after the 9.7a draft's 29–34; B5 can renumber).

### ADR-35: Event topics, partitioning, retention and retry policy
Date: — Status: proposed
Context: Kafka replaces Redis Streams (ADR-34). Topic layout, keys and retry policy decide ordering, isolation and how failures surface.
Options: 1. One `domain-events` topic for everything. 2. **One topic per bounded context, key = aggregate_id.** 3. One topic per event type.
Decision (proposed): 2, with 3 partitions and 7-day retention, auto-create off. Retry policy is declared per consumer: ORDERED (block, retry in place, alert) for ledger/execution/session consumers, UNORDERED (retry topic → DLQ) for the rest. Retry and DLQ topics are per consumer.
Consequences: consumers subscribe only to what they need, and a hot context can't flood the others. More topics to define (kept in code). Changing a partition count later changes key → partition mapping, so choose it once (3 is plenty for one user). Revisit if a consumer needs ordering across contexts (then it needs a different design, not a bigger topic).

---

## Part C — find → replace snippets

The 9.7a draft's snippets already cover §6.3 (D11), the §7 Phase 6 row (D12b), the Kafka line in the §2 diagram (D3) and the Kafka risk (D16). Apply those too.

### `PROJECt.md`

**K1. §2 diagram, Redis line**
```find PROJECt.md
Redis: cache · locks · rate limits · Streams (events, ticks)
```
```replace
Redis: cache · locks · rate limits · ticks stream (B) · Kafka: domain events
```

**K2. §2.1 `events` component**
```find PROJECt.md
| Outbox, relay, consumers, inbox dedupe
```
```replace
| Outbox, relay → Kafka, consumer groups, inbox dedupe, retry/DLQ topics
```

**K3. §12 Interview mapping**
```find PROJECt.md
Phase 6 outbox/inbox, Phase 11 tags
```
```replace
Phase 6 outbox → Kafka + inbox, Phase 11 tags
```

**K4. §12 Interview mapping** (new row after "Exactly-once side effects")
```find PROJECt.md
| Design a stock ticker / live updates
```
```replace
| Kafka vs Redis Streams vs a task queue; rebalances; replay     | Phase 6                                            |
| Design a stock ticker / live updates
```

**K5. §13.3 ADR list**
```find PROJECt.md
7. Outbox + Redis Streams vs Celery-only
```
```replace
7. Outbox + Redis Streams vs Celery-only (**superseded by ADR-34**: Kafka as the event backbone)
```

**K6. §13.3 ADR list** (apply after D20 from the 9.7a draft)
```find PROJECt.md
25. When to port Python code to a Rust kernel (benchmark threshold)
```
```replace
25. When to port Python code to a Rust kernel (benchmark threshold)
- ADR-35: Event topics, partitioning, retention and retry policy
```
> If you've already applied D20, add the ADR-35 line after its ADR-34 line instead.

### `CLAUDE.md`

**K7. Context**
```find CLAUDE.md
(Django backend, Celery, Redis, Postgres + pgvector;
```
```replace
(Django backend, Celery, Kafka, Redis, Postgres + pgvector;
```

**K8. Hard rule 8**
```find CLAUDE.md
If you're unsure how Django, Celery, Redis or Kite behaves
```
```replace
If you're unsure how Django, Celery, Kafka, Redis or Kite behaves
```

**K9. Checklist: Events & async**
```find CLAUDE.md
- Consumers are idempotent (inbox table); ack only after commit.
```
```replace
- Consumers are idempotent (inbox table); Kafka offsets committed only after the DB commit (auto-commit off).
- One outbox relay (leader lock); per-aggregate order kept; ORDERED consumers never use retry topics.
- Nothing from Kite market data, no secrets and no large payloads in Kafka.
```

**K10. Checklist: tasks**
```find CLAUDE.md
- Celery tasks take IDs, not model instances; time limits set; queue chosen deliberately.
```
```replace
- Celery tasks and Kafka messages carry IDs, not model instances or payloads; time limits set; queue/topic chosen deliberately.
```

### `Python_Django_AI_Learning.md`

The learning file has no section on event streaming, and Phase 6 maps to Part 2B. Add a new §2.8b after the Celery section.

**K11. New section before §2.9**
```find Python_Django_AI_Learning.md
## 2.9 Caching & performance
```
```replace
## 2.8b Event streaming: outbox, Kafka & idempotent consumers

**Concepts**

- The dual-write problem; transactional outbox; relay; why at-least-once is the realistic guarantee
- Kafka basics: topics, partitions, keys and per-key ordering, retention, consumer groups, offsets, rebalances, KRaft
- Producer: acks, idempotent producer (what it does and doesn't dedupe); consumer: manual commits after the DB commit, poll deadline, pause/resume
- Inbox table for consumer dedupe; external side effects after commit with an idempotency key
- Retries vs ordering: retry topics and DLQs, and why ordered consumers must block instead
- Schema evolution: additive changes, versioned types, contract tests
- Kafka vs Redis Streams vs a task queue (Celery): what each is for

**Prove it**

- [ ] Kill a consumer between the DB commit and the offset commit; show the redelivery is skipped by the inbox
- [ ] Stop the broker while the API writes; show the outbox grows and drains with no loss when it comes back
- [ ] Break per-aggregate ordering with a retry topic on purpose, then fix it with the ORDERED policy

**Interview questions**

- [ ] Your consumer processed a message but crashed before committing the offset. What happens?
- [ ] When would you choose Kafka over a task queue, and when not?

## 2.9 Caching & performance
```

**K12. Part 2B "Done when"**
```find Python_Django_AI_Learning.md
- [ ] Idempotent Celery task survives a killed worker without duplicates
```
```replace
- [ ] Idempotent Celery task survives a killed worker without duplicates
- [ ] Outbox → Kafka → consumer chaos run: zero lost, zero duplicated side effects
```

---

## Part D — what else changes (no edits needed now)

- **Phase 12:** `ws-fanout` reads ticks from Redis (unchanged), and reads notification/job events from Kafka consumer groups.
- **Phase 9.7a draft:** its "Kafka in docker-compose + consumer framework" task was already moved here.
- **DevOps (mine, when you start Phase 6):** a Kafka service in `docker-compose.yml` with a healthcheck and memory limit, a `make topics` target, a Kafka service in CI for the integration tests, and an entry in `reviews/devops-log.md`. Not before: you're in Phase 0, and an unused broker only costs RAM.
- **B5 consistency pass:** check ADR numbers 29–35 against B2/B3, and that no other draft still says "Redis Streams" for domain events.
