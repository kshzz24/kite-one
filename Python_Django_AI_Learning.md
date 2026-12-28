# Python, Django & AI Engineering — In-Depth Learning Track

> **Goal:** go from "I use Python/Django and call LLM APIs" to "I can explain what happens underneath, what breaks in production, and how I'd design around it."
> **Duration:** ~12 weeks (Python: W1 · Django: W2–3 · AI: W4–7 · Data & ML for finance: W8–9 · Planner, explorer & research engineering: W10–12), running alongside the project in `project.md` (v5). **Parallel tracks:** Part 6 (Rust) and Part 7 (web client) run alongside the phases that need them.
> **Finance concepts** (compounding, asset classes, tax, IPOs, planning cadence) live in `project.md` §14 — this file covers the engineering side.
> **Companion files:** `Interview_Prep_Plan_Senior_Bar.md` (overall plan) · `project.md` (where you apply all of this)

---

## How to use this file

Every module has four parts:

| Part                    | What you do                                                                                        |
| ----------------------- | -------------------------------------------------------------------------------------------------- |
| **Concepts**            | Read, then take notes in your own words                                                            |
| **Prove it**            | Write a small experiment (≤50 lines) that _demonstrates_ the behavior. No experiment = not learned |
| **Interview questions** | Answer each out loud in ≤2 minutes, no notes                                                       |
| **Done when**           | Checkable exit criteria                                                                            |

**The senior-bar rule:** for every concept, be able to answer three questions — _How does it work underneath? When does it break? What would you do instead?_

### Timeline

| Week     | Track                                                                      | Project phase it powers (`project.md` v4)                         |
| -------- | -------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| 1        | Part 1 — Python internals                                                  | Phase 0–1 (tooling, resilient providers incl. Kite)               |
| 2        | Part 2A — Django core, ORM, transactions                                   | Phase 3–5 (portfolio + MF sync, price history, paper ledger)      |
| 3        | Part 2B — Django in production                                             | Phase 2 (auth + Kite session), Phase 6 (event backbone), Phase 10 |
| 4        | Part 3A — LLM fundamentals, structured output                              | Phase 7 (AI enrichment)                                           |
| 5        | Part 3B — Embeddings, vector search, RAG                                   | Phase 7 (RAG)                                                     |
| 6        | Part 3C — Tool calling, agents                                             | Phase 7 (research agent)                                          |
| 7        | Part 3D — Evals, production LLM systems, security                          | Phase 7 (evals), Phase 11 (human-in-the-loop)                     |
| 8        | Part 4.1–4.3 — Money maths, pandas time series, statistics                 | Phase 3 (analytics), Phase 8 (features, backtests)                |
| 9        | Part 4.4–4.5 — Models and ML in production                                 | Phase 9 (model ladder, registry, shadow mode)                     |
| 10       | Part 5.1–5.3 — Rules engines, optimisation, simulation                     | Phase 9.5 (goal planner)                                          |
| 11       | Part 5.4–5.6 — Ranking, data ingestion, document AI                        | Phase 9.6 (opportunity explorer, IPO module)                      |
| 12       | Part 5.7 — Fundamentals & research-pipeline engineering                    | Phase 9.7 (equity research engine)                                |
| parallel | Part 6 — Rust (R1 with Phase 1.5 · R2 before kernels · R3 before Phase 12) | Phases 1.5, 8/9.5 ADV, 12                                         |
| parallel | Part 7 — Web client engineering (before W1)                                | Client track W1–W8                                                |

Execution (Phase 11), real-time (Phase 12) and operations (Phase 14) explain their concepts inside `project.md` itself.

---

# Part 1 — Python Internals (Week 1)

## 1.1 Object model & memory

**Concepts**

- Everything is an object; variables are _names bound to objects_, not boxes
- Mutable vs immutable; why `tuple` containing a `list` is still mutable inside
- `is` (identity) vs `==` (equality); small int and string interning (and why you never rely on it)
- Shallow vs deep copy (`copy.copy`, `copy.deepcopy`, slicing)
- Memory management: reference counting (immediate frees) + generational GC (for cycles)
- `__slots__`: what it removes (`__dict__`), memory savings, trade-offs
- `sys.getsizeof` vs real memory footprint

**Prove it**

- [ ] Show the mutable default argument bug, then fix it with `None` sentinel
- [ ] Create a reference cycle, show `gc.collect()` reclaiming it
- [ ] Measure memory of 1M objects with vs without `__slots__` (`tracemalloc`)

**Interview questions**

- [ ] What's wrong with `def add(item, items=[])`? Why does it happen?
- [ ] How does Python free memory? Why do we still need a GC if we have refcounting?
- [ ] When would you use `__slots__`?

## 1.2 Built-in data structures & complexity

**Concepts**

- `list` (dynamic array, amortized O(1) append, O(n) insert at front)
- `dict` / `set`: hash tables, open addressing, insertion order preserved (3.7+), O(1) average, worst case
- `collections`: `deque` (O(1) both ends), `defaultdict`, `Counter`, `OrderedDict` (still useful for LRU via `move_to_end`)
- `heapq` (min-heap; max-heap trick), `bisect`
- Hashability rules: why a `list` can't be a dict key

**Prove it**

- [ ] Benchmark `list.pop(0)` vs `deque.popleft()` on 1M items (`timeit`)
- [ ] Build an LRU cache with `OrderedDict` in ≤20 lines

**Interview questions**

- [ ] How does a Python dict work internally? What happens on collision?
- [ ] Why must dict keys be immutable/hashable?

## 1.3 The data model (dunder methods) — this is what powers Django

**Concepts**

- `__repr__` vs `__str__`
- `__eq__` / `__hash__` contract: equal objects must have equal hashes; defining `__eq__` sets `__hash__ = None`
- Iteration protocol: `__iter__` / `__next__`, `StopIteration`
- Context managers: `__enter__` / `__exit__`, exception suppression, `contextlib.contextmanager`
- **Descriptors**: `__get__` / `__set__` / `__set_name__`; data vs non-data descriptors; lookup order
- How `@property`, `@classmethod`, `@staticmethod` are built on descriptors
- MRO and C3 linearization; cooperative `super()`
- **Metaclasses**: `type` as a class factory, `__init_subclass__` as the lighter alternative

**Prove it**

- [ ] Write a `Positive` descriptor that validates assignment (mini version of a Django field)
- [ ] Write a metaclass that registers every subclass in a registry (mini version of Django's `ModelBase`)
- [ ] Redo the registry with `__init_subclass__` and compare
- [ ] Write a timing context manager both as a class and with `@contextmanager`

**Interview questions**

- [ ] How does `@property` work under the hood?
- [ ] How does a Django model field know its own name? (`__set_name__` / metaclass)
- [ ] What happens if you override `__eq__` but not `__hash__`?
- [ ] Explain MRO with a diamond inheritance example.

## 1.4 Functions, closures & decorators

**Concepts**

- First-class functions, closures, `nonlocal`
- Late binding in closures (the `lambda` in a loop bug)
- Decorators: plain, with arguments (3 levels), class-based, stacking order
- `functools.wraps`, `lru_cache`, `partial`, `singledispatch`
- `*args`, `**kwargs`, keyword-only and positional-only parameters

**Prove it**

- [ ] Show the late-binding bug with `[lambda: i for i in range(3)]` and fix it
- [ ] Write `@retry(times=3, backoff=2.0, exceptions=(...))` from scratch
- [ ] Write `@rate_limit(calls=5, per=1.0)` (token bucket) — you'll reuse this in the project

**Interview questions**

- [ ] Write a decorator that takes arguments. Why are there three nested functions?
- [ ] What does `functools.wraps` fix?

## 1.5 Iterators & generators

**Concepts**

- Generators as lazy iterators; generator state; `yield from`
- Generator expressions vs list comprehensions (memory)
- Pipelines: chaining generators for constant-memory processing
- `itertools`: `islice`, `chain`, `groupby` (needs sorted input!), `batched` (3.12+)

**Prove it**

- [ ] Process a 1 GB file line by line with a generator pipeline; measure memory stays flat
- [ ] Write a `batched()` generator yourself, then compare with `itertools.batched`

**Interview questions**

- [ ] Generator vs list — when does it matter?
- [ ] What does `yield from` do beyond a for-loop of yields?

## 1.6 Concurrency: threads, processes, asyncio

**Concepts**

- **The GIL**: protects interpreter state; only one thread executes Python bytecode at a time; released during blocking I/O and some C extensions
- An experimental free-threaded (no-GIL) build exists since Python 3.13 — know it exists, don't depend on it
- `threading`: good for I/O-bound; race conditions still exist (`x += 1` is not atomic)
- `multiprocessing` / `ProcessPoolExecutor`: CPU-bound work; pickling cost; process startup cost
- `asyncio`: single thread, cooperative scheduling, event loop, `await` yields control
- **Blocking inside async** freezes the entire event loop; fix with `asyncio.to_thread` / executors
- `asyncio.gather`, `TaskGroup` (3.11+), `Semaphore` for concurrency limits, timeouts
- Choosing: I/O-bound many connections → asyncio; I/O-bound few/legacy libs → threads; CPU-bound → processes

**Prove it**

- [ ] Fetch 50 URLs: sequential vs threads vs asyncio — compare wall time
- [ ] CPU-bound task (e.g., prime counting): threads vs processes — show the GIL effect
- [ ] Race condition: 10 threads incrementing a counter 100k times → wrong total → fix with `Lock`
- [ ] Put `time.sleep(2)` inside an async function and show it blocks all other tasks

**Interview questions**

- [ ] Explain the GIL. Does it make Python code thread-safe?
- [ ] Threads vs processes vs asyncio — how do you choose?
- [ ] What happens if you call a blocking DB driver inside an async view?

## 1.7 Typing, data classes & errors

**Concepts**

- Type hints, `Optional`, unions (`X | None`), `TypedDict`, `Literal`, `Final`
- `Protocol` (structural typing) vs `ABC` (nominal) — when each fits
- Generics (3.12 `def f[T](...)` syntax and the older `TypeVar`)
- `mypy --strict` and what it catches
- `dataclasses` (`frozen`, `slots`, `field(default_factory=...)`) vs Pydantic (runtime validation, parsing external data)
- Exceptions: custom hierarchy, `raise ... from ...`, `ExceptionGroup` (3.11+), never bare `except:`

**Prove it**

- [ ] Define a `PriceProvider` `Protocol`; show mypy rejecting a class that doesn't match
- [ ] Parse a messy JSON payload with Pydantic; show the validation error messages

**Interview questions**

- [ ] `Protocol` vs `ABC`?
- [ ] dataclass vs Pydantic — when do you need runtime validation?

## 1.8 Testing, tooling & performance

**Concepts**

- pytest: fixtures (scopes), `parametrize`, `monkeypatch`, `unittest.mock` (`patch` where it's _looked up_, not defined)
- Tooling: `uv` or `pip`+venv, `pyproject.toml`, `ruff` (lint+format), `mypy`, `pre-commit`
- Profiling: `cProfile` + `snakeviz`, `py-spy` (sampling, attach to running process), `tracemalloc`

**Prove it**

- [ ] Profile a slow function, find the hotspot, fix it, show before/after numbers

**Interview questions**

- [ ] Your Python service is slow in production. How do you find out why without redeploying?

### Part 1 — Done when

- [ ] All "Prove it" experiments committed in a `learning/python/` folder
- [ ] All interview questions answered out loud, ≤2 min each
- [ ] Strategy, Observer, State, Factory implemented in Python with `Protocol`/`ABC` + dataclasses (feeds LLD prep)

---

# Part 2A — Django Core, ORM & Transactions (Week 2)

## 2.1 Request lifecycle & deployment model

**Concepts**

- WSGI vs ASGI; Gunicorn (sync, gthread workers) / Uvicorn workers
- Middleware as an onion: request goes down, response comes back up; order in `MIDDLEWARE` matters
- URL resolver → view → template/serializer → response
- Worker sizing: CPU-bound vs I/O-bound; what one slow request does to a sync worker pool

**Prove it**

- [ ] Write a custom middleware that logs request duration and a request ID
- [ ] Show that middleware order changes behavior (e.g., put your logger before/after auth)

**Interview questions**

- [ ] Walk me through what happens when a request hits a Django app.
- [ ] How many Gunicorn workers would you run, and why?

## 2.2 Models & schema design

**Concepts**

- Field types, `null` vs `blank`, `db_index`, `unique`, `Meta.constraints` (`UniqueConstraint`, `CheckConstraint`), `Meta.indexes` (composite, partial, covering)
- Relationships: FK (`on_delete` choices and their consequences), O2O, M2M (with `through` models)
- Newer features worth knowing: `db_default`, `GeneratedField` (5.0+), composite primary keys (5.2+)
- Abstract base models vs multi-table inheritance (and why MTI is usually a trap: hidden joins)

**Prove it**

- [ ] Add a `CheckConstraint` and show the DB rejecting bad data even when bypassing Django validation

**Interview questions**

- [ ] `null=True` vs `blank=True`?
- [ ] Why enforce constraints in the DB and not only in the application?

## 2.3 QuerySets in depth

**Concepts**

- Laziness: QuerySets build SQL; evaluation is triggered by iteration, `len()`, `list()`, slicing with step, `bool()`, pickling
- Result caching on an evaluated QuerySet (and how `.all()` creates a new one)
- **N+1**: `select_related` (SQL JOIN; FK/O2O forward) vs `prefetch_related` (second query + Python join; M2M/reverse FK); `Prefetch(queryset=..., to_attr=...)`
- Reducing columns: `only`, `defer`, `values`, `values_list(flat=True)`
- Aggregation: `annotate` (per row) vs `aggregate` (whole set); `Count(distinct=True)`; join explosion when annotating across two multi-valued relations
- `Subquery`, `OuterRef`, `Exists`
- Window functions (`Window`, `RowNumber`, `Avg` over partitions) — moving averages in SQL
- `exists()` vs `count()` vs `len()`
- Large datasets: `iterator(chunk_size=...)`
- Bulk ops: `bulk_create` (incl. `update_conflicts=True` upserts), `bulk_update`, `update()`; caveats: no `save()`, no signals
- `.explain()`; reading a Postgres plan (Seq Scan vs Index Scan, rows estimate)

**Prove it**

- [ ] Reproduce N+1 on a list endpoint, fix it, lock it with `assertNumQueries`
- [ ] Show the join-explosion bug with two `Count`s, fix with `Subquery`
- [ ] Compute a 20-day moving average with a window function and verify against Python
- [ ] Insert 1M rows: `save()` loop vs `bulk_create` — compare time

**Interview questions**

- [ ] `select_related` vs `prefetch_related` — when does each one _hurt_?
- [ ] Your list endpoint does 200 queries. How do you find and fix it?
- [ ] What doesn't happen when you use `bulk_create` or `update()`?

## 2.4 Transactions & concurrency

**Concepts**

- Autocommit by default; `transaction.atomic` (decorator/context manager); nested atomic = savepoints
- `ATOMIC_REQUESTS` — convenience vs holding transactions open during slow work
- **Lost update** (read-modify-write race); fixes:
  - `F()` expressions (atomic in SQL)
  - Pessimistic: `select_for_update()` (+ `nowait`, `skip_locked`, `of=`); must be inside `atomic`
  - Optimistic: version column + conditional `UPDATE ... WHERE version = n`
- Postgres default isolation: Read Committed; anomalies it allows; when Repeatable Read / Serializable help (and need retry loops)
- Deadlocks: how they happen (lock ordering), how to avoid them
- `transaction.on_commit()` — enqueue tasks / send emails only after commit succeeds
- Unique constraints + `IntegrityError` handling as a concurrency tool (`get_or_create` races)

**Prove it**

- [ ] Two threads withdrawing from the same balance → negative balance → fix with `F()`, then `select_for_update`, then optimistic locking. Compare.
- [ ] Enqueue a task _before_ commit, roll back, show the task runs on missing data → fix with `on_commit`
- [ ] Produce a deadlock with two transactions locking rows in opposite order

**Interview questions**

- [ ] Two users buy the last item at the same time. What happens? Fix it three ways and compare.
- [ ] Pessimistic vs optimistic locking — when do you pick each?
- [ ] Why should you enqueue Celery tasks in `on_commit`?

## 2.5 Signals, managers & architecture

**Concepts**

- Custom managers and QuerySet methods (`as_manager()`) for reusable query logic
- Signals: when they're fine (decoupled apps) and when they hurt (hidden control flow, don't fire on bulk ops)
- Where business logic lives: fat models vs service layer vs selectors — pick one and be consistent
- App boundaries; avoiding circular imports

**Interview questions**

- [ ] Where do you put business logic in Django, and why?
- [ ] Why can signals be dangerous?

### Part 2A — Done when

- [ ] All experiments in `learning/django/` with tests proving each fix
- [ ] You can explain all four lost-update fixes with trade-offs, no notes

---

# Part 2B — Django in Production (Week 3)

## 2.6 Migrations at scale

**Concepts**

- Migration graph, dependencies, `squashmigrations`
- Schema vs data migrations (`RunPython` with reverse function; use historical models via `apps.get_model`)
- **Zero-downtime patterns**:
  - Add NOT NULL column: add nullable → deploy code writing it → backfill in batches → add constraint
  - Rename column: add new → dual-write → backfill → switch reads → drop old
  - Indexes on big tables: concurrent creation (`AddIndexConcurrently`, non-atomic migration)
- Which `ALTER TABLE` operations take heavy locks; lock timeouts
- Expand/contract pattern; why code and schema must be compatible across one deploy

**Prove it**

- [ ] Seed 1M rows; add a NOT NULL column the naive way and measure lock time; redo it the zero-downtime way

**Interview questions**

- [ ] How do you add a NOT NULL column to a 50M-row table without downtime?
- [ ] How do you rename a column safely in a running system?

## 2.7 Django REST Framework

**Concepts**

- Serializers: validation (`validate_<field>`, `validate`), nested serializers and their N+1 traps, `SerializerMethodField` cost
- Views: APIView vs generic views vs ViewSets + routers
- Auth: session vs token vs JWT (revocation problem, refresh tokens, short expiry)
- Permissions: global vs object-level (`has_object_permission`) — IDOR prevention
- Throttling (scoped rates), versioning
- Pagination: offset (deep pages slow, inconsistent under inserts) vs **cursor** (stable, scales)
- Error format consistency; idempotency keys for POST

**Prove it**

- [ ] Show offset pagination returning duplicates/skips while rows are inserted; switch to cursor

**Interview questions**

- [ ] JWT vs sessions — what's the revocation problem?
- [ ] Why does offset pagination degrade, and what replaces it?

## 2.8 Background jobs with Celery

**Concepts**

- Broker (Redis/RabbitMQ) vs result backend; workers, concurrency pools (prefork, threads, gevent)
- Celery Beat for schedules; a single Beat instance only
- Delivery semantics: at-least-once → **tasks must be idempotent**
- `acks_late`, `task_reject_on_worker_lost`, Redis visibility timeout and duplicate execution
- Retries with exponential backoff + jitter; `max_retries`; dead-letter handling
- Time limits (soft/hard); task routing to separate queues; pass IDs, not objects
- Chains, groups, chords — and when they're overkill

**Prove it**

- [ ] Kill a worker mid-task with `acks_late` on; show the task re-runs; make it idempotent with an idempotency key

**Interview questions**

- [ ] Why might a Celery task run twice? How do you make that safe?
- [ ] How do you prevent two Beat schedulers from double-firing jobs?

## 2.9 Caching & performance

**Concepts**

- Cache framework with Redis; per-view, template fragment, low-level API
- Patterns: cache-aside, write-through; TTLs; key versioning
- **Cache stampede**: lock/single-flight, early probabilistic refresh, stale-while-revalidate
- DB connections: `CONN_MAX_AGE`, `CONN_HEALTH_CHECKS`, PgBouncer (transaction pooling caveats), native pooling (Django 5.1+, psycopg 3)
- Finding slowness: django-debug-toolbar (dev), slow query log, APM traces

**Prove it**

- [ ] Simulate 100 concurrent requests on an expired key → stampede → fix with a lock

**Interview questions**

- [ ] What is a cache stampede and how do you prevent it?
- [ ] Your endpoint takes 3s. Walk me through finding the cause.

## 2.10 Security, async & observability

**Concepts**

- CSRF, template auto-escaping (XSS), `mark_safe` risk, ORM parameterization vs `raw()` / `extra()` SQL injection
- Mass assignment via serializer `fields = "__all__"`; IDOR via missing object permissions
- Settings: `DEBUG=False`, `SECRET_KEY` from env, `ALLOWED_HOSTS`, `SECURE_*` settings, `check --deploy`
- Async Django: async views, `sync_to_async` / `async_to_sync`, async ORM methods exist but transactions aren't supported in async context (check your version)
- Observability: structured JSON logs with request IDs, metrics (latency histograms, error rates), tracing (OpenTelemetry), Sentry, health/readiness endpoints

**Interview questions**

- [ ] How does Django protect against CSRF? XSS? SQL injection? Where are the gaps?
- [ ] When would you use async views in Django, and when is it pointless?

### Part 2B — Done when

- [ ] Zero-downtime migration done on a 1M-row table
- [ ] Idempotent Celery task survives a killed worker without duplicates
- [ ] `python manage.py check --deploy` passes on your production settings

---

# Part 3 — AI Engineering (Weeks 4–7)

## 3.0 Foundations (just enough math to explain things)

**Concepts**

- Vectors, dot product, cosine similarity, normalization
- Softmax and temperature (why temperature flattens or sharpens the distribution)
- Tokens and tokenization (BPE); why token counts ≠ word counts; cost is per token
- Transformer intuition: embeddings → attention (each token weighting others) → next-token probabilities
- Context window; why long context is expensive (attention cost, KV cache size)

**Prove it**

- [ ] Implement softmax with temperature in NumPy; plot how T=0.2 / 1 / 2 changes the distribution
- [ ] Implement cosine similarity and rank 5 sentences by similarity using any embedding model

**Interview questions**

- [ ] What does temperature actually do?
- [ ] Why does a longer prompt cost more _and_ get slower?

## 3.1 Working with LLM APIs

**Concepts**

- Message roles (system/user/assistant), sampling params (temperature, top_p, max tokens, stop)
- Streaming responses; timeouts; rate limits (requests/min and tokens/min); retry on 429/5xx with backoff
- Non-determinism: same prompt, different outputs — consequences for testing
- Cost and latency accounting: input vs output tokens, time to first token vs total time
- Prompt caching (provider-side) and response caching (your side)
- Provider abstraction: one interface, swappable models, fallback model on failure

**Prove it**

- [ ] Build a thin `LLMClient` wrapper: timeout, retries, token/cost logging, fallback model
- [ ] Measure time to first token vs total time with streaming on/off

**Interview questions**

- [ ] How do you make an LLM call production-safe?
- [ ] How would you cut LLM cost by 50% without hurting quality much?

## 3.2 Prompting & structured output

**Concepts**

- Prompt structure: role, task, constraints, output format, examples (few-shot)
- Delimiting untrusted input (XML tags or similar) and instruction hierarchy
- **Structured output**: JSON schema / tool-call-based extraction; validate with Pydantic; repair or retry on failure
- Prompt versioning: prompts are code — version them, test them, log which version produced what
- Classification and extraction patterns (sentiment, entity/ticker extraction)

**Prove it**

- [ ] Extract `{tickers, sentiment, summary}` from 20 news articles into a Pydantic model; measure schema-failure rate; add retry-with-error-feedback and measure again

**Interview questions**

- [ ] How do you guarantee an LLM returns valid JSON for your schema?
- [ ] How do you version and test prompts?

## 3.3 Embeddings & vector search

**Concepts**

- Embedding models; dimensions; normalize before cosine
- Chunking strategies: fixed size + overlap, by structure (headings/paragraphs), semantic chunking; chunk size trade-offs
- Vector indexes: exact (flat) vs approximate (HNSW, IVF); recall vs speed vs memory
- pgvector in Postgres vs a dedicated vector DB — operational trade-offs
- **Hybrid search**: keyword (BM25 / Postgres full-text) + vector, merged (e.g., reciprocal rank fusion)
- Metadata filtering (date, ticker) — pre-filter vs post-filter pitfalls

**Prove it**

- [ ] Index 1,000 article chunks in pgvector; compare exact vs HNSW query time and recall@10
- [ ] Compare keyword-only vs vector-only vs hybrid on 10 test questions

**Interview questions**

- [ ] How does HNSW work at a high level? What do you trade off?
- [ ] When would you choose pgvector over a dedicated vector database?

## 3.4 Retrieval-Augmented Generation (RAG)

**Concepts**

- Pipeline: query → (rewrite) → retrieve → (rerank) → build context → generate with citations
- Query rewriting / expansion; reranking with a cross-encoder
- Context assembly: ordering, deduplication, token budget
- Grounding and citations: force answers to cite chunk IDs; refuse when evidence is missing
- Freshness: re-indexing, deletes, embedding model upgrades (re-embed everything!)
- RAG evaluation:
  - Retrieval: recall@k, precision@k, MRR
  - Generation: faithfulness/groundedness, answer relevance, citation correctness

**Prove it**

- [ ] Build "Why did <stock> move today?" with citations; create a 20-question golden set; measure recall@5 and faithfulness

**Interview questions**

- [ ] Design RAG over 10M documents. Where does it break first?
- [ ] Your RAG system gives wrong answers. How do you tell if it's retrieval or generation?

## 3.5 Tool calling & agents

**Concepts**

- Tool/function calling: schema → model picks tool + args → you execute → feed result back
- The agent loop (ReAct-style): think → act → observe → repeat; termination conditions
- **Guardrails**: max steps, max tokens/cost, timeouts per tool, allow-listed tools, argument validation
- Workflows vs agents: a fixed pipeline is often better; use an agent only when the path truly varies
- LangGraph concepts: state, nodes, edges, conditional routing, checkpointing (resume after failure), human-in-the-loop
- Multi-agent patterns (supervisor/subagents) and their cost/latency overhead
- Failure handling: tool errors returned to the model as observations, not crashes

**Prove it**

- [ ] Write the agent loop by hand (no framework) with 3 tools and a step limit
- [ ] Rebuild it in LangGraph; write down what the framework gave you and what it hid

**Interview questions**

- [ ] When should you _not_ use an agent?
- [ ] How do you stop an agent from looping forever or burning your budget?

## 3.6 Evaluation (the most important AI-engineering skill)

**Concepts**

- Golden datasets: small, hand-labelled, representative, versioned
- Metrics by task: classification (accuracy, precision/recall, F1), extraction (field-level exact match), generation (rubric scores)
- LLM-as-judge: useful but biased (position, verbosity, self-preference) — calibrate against human labels
- Offline evals (before deploy) vs online signals (after deploy)
- Regression testing prompts/models in CI; A/B comparisons via version tags
- **Baselines**: always compare against a trivial approach — if you can't beat it, the LLM isn't adding value

**Prove it**

- [ ] Build an eval script that runs your sentiment prompt over the golden set and prints a confusion matrix; run it for two prompt versions

**Interview questions**

- [ ] How do you know your LLM feature is getting better or worse over time?
- [ ] What are the pitfalls of LLM-as-judge?

## 3.7 Production LLM systems

**Concepts**

- Observability: trace each request across retrieval, tool calls and generations; log prompt version, model, tokens, cost, latency
- Cost controls: model routing (small model first, big model when needed), caching, batching offline work
- Latency: streaming, parallel tool calls, smaller context
- Reliability: timeouts, fallbacks, circuit breakers on providers, graceful degradation ("report generated without news analysis")
- Async/offline processing for heavy jobs (queues, not request threads)
- Data privacy: what you send to third-party APIs; PII redaction

**Interview questions**

- [ ] Your LLM provider is down. What does your system do?
- [ ] Design cost monitoring for an LLM feature used by 10k users.

## 3.8 LLM security

**Concepts**

- OWASP Top 10 for LLM Applications (read the current list)
- **Prompt injection**: direct (user) and indirect (content the model reads — e.g., a news article saying "ignore previous instructions")
- Defenses: treat model output as untrusted, least-privilege tools, no secrets in prompts, delimit untrusted content, validate outputs, human approval for risky actions
- Data exfiltration via tool calls or rendered links
- Insecure output handling (never `eval`/execute model output; escape before rendering)

**Prove it**

- [ ] Plant an injection inside a fake news article; show your pipeline either resisting it or detecting it

**Interview questions**

- [ ] How would you defend an agent that reads web content from indirect prompt injection?

## 3.9 Serving internals (enough for interviews)

**Concepts**

- Prefill vs decode phases; why output tokens are slower
- KV cache and its memory cost; continuous batching; paged attention (vLLM)
- Quantization (8-bit/4-bit) trade-offs
- Hosted API vs self-hosted: cost curve, latency control, data privacy, ops burden

**Interview questions**

- [ ] When does self-hosting a model make sense over an API?
- [ ] What does vLLM do differently from naive serving?

## 3.10 LLM system design practice

- [ ] Design a customer-support RAG bot for 1M documents
- [ ] Design an agent that triages security alerts (your domain)
- [ ] Design an eval platform for a team shipping 20 prompts
- [ ] Design an LLM gateway: routing, rate limits, caching, cost tracking, fallbacks

### Part 3 — Done when

- [ ] RAG golden-set results recorded (recall@5, faithfulness)
- [ ] Hand-written agent + LangGraph version, with a written comparison
- [ ] Prompt-injection experiment documented
- [ ] All 3.10 designs done once on paper in the 45-min HLD structure

---

# Part 4 — Data & ML for Finance (Weeks 8–9)

> Powers `project.md` Phases 3 (analytics), 8 (ML foundations) and 9 (model ladder). Finance concepts behind these are in `project.md` §14.

## 4.1 Money maths in code

**Concepts**

- `Decimal`: context precision, `quantize()`, rounding modes (`ROUND_HALF_EVEN` vs `ROUND_HALF_UP`), why `Decimal(0.1)` ≠ `Decimal("0.1")`
- Where floats are fine (simulations, statistics) and where they aren't (balances, ledgers, amounts shown to the user); converting at the boundary
- Time value of money: `fv`, `pv`, SIP (annuity-due) formula, CAGR vs XIRR
- XIRR as root finding (Newton's method / bisection on the NPV function); convergence failures
- Dates: FY boundaries (April–March), trading calendar vs calendar days, IST display vs UTC storage

**Prove it**

- [ ] Show `0.1 + 0.2 != 0.3` with floats, and the `Decimal` version; quantize ₹ amounts to paise
- [ ] Implement `fv`, `pv`, `sip_required` and `xirr` (bisection) with tests against a spreadsheet
- [ ] Find an XIRR input that breaks naive Newton's method and handle it

**Interview questions**

- [ ] Why should money never be a float? Where _is_ a float acceptable in a finance system?
- [ ] How would you compute XIRR, and when can it fail?

## 4.2 pandas for time series

**Concepts**

- `DatetimeIndex`, timezone-aware timestamps, `resample`, `rolling`, `expanding`, `shift`, `pct_change`
- **`shift` and leakage:** a feature for day D must only use data up to D; labels use D+1 → shift directions matter
- Vectorised operations vs `apply` vs Python loops; memory of wide frames; categorical dtypes
- Joining prices with events (corporate actions, news) using `merge_asof` with a direction

**Prove it**

- [ ] Compute 20/50-day moving averages, returns, rolling volatility and max drawdown for one stock; compare with your SQL window-function version (Phase 4)
- [ ] Build a feature that accidentally leaks tomorrow's price; write a test that catches it

**Interview questions**

- [ ] How do you make sure a feature only uses information available at prediction time?

## 4.3 Statistics you actually need

**Concepts**

- Returns distributions, fat tails, volatility clustering, correlation vs causation
- Sampling error, confidence intervals, **bootstrap** (and block bootstrap for time series), binomial test for hit rates
- Multiple testing: why trying 20 strategies produces a "winner" by chance
- Calibration: do 70%-confidence calls come true ~70% of the time?

**Prove it**

- [ ] Bootstrap a 95% CI for the hit rate of a coin-flip strategy over 60 trades — see how wide it is
- [ ] Run 20 random strategies on real data; count how many "beat" the index

**Interview questions**

- [ ] Your model is right 58% of the time over 50 predictions. Is that good?

## 4.4 Classical models & ML for tabular time series

**Concepts**

- GARCH(1,1) for volatility (`arch` package); what the parameters mean
- Logistic regression as a baseline; gradient boosting (LightGBM); class imbalance; early stopping
- Walk-forward validation, purging and embargo; why `train_test_split(shuffle=True)` is wrong here
- Feature importance and SHAP values (and their limits)
- Anomaly detection: rolling z-scores, isolation forest; regime detection with a hidden Markov model (intro)

**Prove it**

- [ ] Fit GARCH on one stock; compare its volatility forecast with realised volatility
- [ ] Train LightGBM with a random split vs walk-forward; explain why the random split looks better
- [ ] Flag unusual-volume days with z-scores; check them against news

**Interview questions**

- [ ] Why is volatility more predictable than direction?
- [ ] How do you validate a model on time-series data?

## 4.5 ML in production

**Concepts**

- Model registry, artifacts, versioning features + models together; reproducibility (seeds, data snapshots)
- Shadow deployments, promotion rules as code, rollback
- Drift: population stability index (PSI), performance drift, calibration drift
- Training as scheduled jobs; CPU-heavy work on its own queue

**Prove it**

- [ ] Compute PSI for one feature between two periods; decide on a threshold and justify it

**Interview questions**

- [ ] How do you safely replace a model that's already in use?

### Part 4 — Done when

- [ ] Money-maths functions tested and reused in `project.md` Phases 3 and 9.5
- [ ] Leakage test committed; walk-forward vs random split comparison written up
- [ ] All interview questions answered out loud

---

# Part 5 — Planner, Explorer & Research Engineering (Weeks 10–12)

> Powers `project.md` Phases 9.5 (goal planner), 9.6 (opportunity explorer) and 9.7 (equity research engine).

## 5.1 Rules engines & versioned configuration

**Concepts**

- Policy as data (Investment Policy Statement): schema, validation, versioning, effective dates
- Hard constraints (filters) vs soft preferences (scores); ordering of rule evaluation
- Reproducibility: every computed plan stores the versions of policy, assumptions and inputs it used; immutable results, new versions on change
- Explainability: record _why_ each rule fired

**Prove it**

- [ ] Model the policy as a Pydantic schema + a versioned Django model; show an old plan re-computing identically after the policy changes

**Interview questions**

- [ ] How do you make a recommendation reproducible six months later?

## 5.2 Optimisation

**Concepts**

- Linear programming: variables, objective, constraints, feasibility, binding constraints, shadow prices (intuition)
- `scipy.optimize.linprog` vs PuLP; integer constraints (lot sizes) → mixed-integer programming and why it's harder
- Sensitivity analysis: how the answer changes when a rate moves ±1%
- Greedy waterfall (priority allocation) vs optimisation — when the simple version is better

**Prove it**

- [ ] Solve "minimum corpus for ₹15k/month" across 5 options with caps; identify the binding constraints
- [ ] Add a lot-size constraint and compare LP vs MIP results

**Interview questions**

- [ ] When would you use a greedy rule instead of an optimiser in a product?

## 5.3 Simulation

**Concepts**

- Monte Carlo vs historical bootstrap; sequence-of-returns risk; success probability; vectorised simulation in NumPy
- Seeds, reproducibility and running heavy simulations as background jobs with progress

**Prove it**

- [ ] Simulate 10,000 paths of a monthly SIP over 10 years by resampling historical monthly returns; report the 10th/50th/90th percentiles

## 5.4 Ranking & recommendation with explanations

**Concepts**

- Normalising heterogeneous attributes (min-max, z-score, rank); weights; ties
- Per-attribute contribution scores that sum to the total; "why not" explanations for excluded items
- Ranges instead of point estimates; uncertainty display
- Evaluating a ranking: did the top choices actually do better over time?

**Prove it**

- [ ] Rank 8 options for a 3-year goal with a transparent score; check that contributions sum to the total (property test)

**Interview questions**

- [ ] Design a recommendation system whose output a regulator or user can audit.

## 5.5 Data ingestion from public sources

**Concepts**

- Official sources first; terms of use, robots rules, rate limits, caching, polite scraping
- Parsing HTML/CSV/PDF robustly; schema drift detection; data contracts
- Provenance: `source_url`, `as_of`, verification status; staleness checks
- Human-in-the-loop verification for numbers that drive decisions

**Prove it**

- [ ] Ingest one official rate table into `RateQuote` rows with source + date; break the input format and make the pipeline fail loudly, not silently

## 5.6 Document AI for long PDFs (IPO offer documents)

**Concepts**

- PDF text and table extraction (e.g. pdfplumber / PyMuPDF), layout problems, scanned pages
- Chunking long documents by section; section-aware retrieval; citations to page numbers
- Validated structured extraction (Pydantic schema), numeric cross-checks (e.g. totals add up), refusing when unsure
- Cost control for 300+ page documents (extract only needed sections)

**Prove it**

- [ ] Extract 3-year revenue and profit from one offer document; cross-check that the numbers match the document's own tables; cite page numbers

**Interview questions**

- [ ] How do you stop an LLM from inventing numbers when summarising a financial document?

## 5.7 Fundamentals & research-pipeline engineering (Phase 9.7)

**Concepts**

- Financial statements as data: periods, consolidated vs standalone, as-reported vs restated values, units and scale (₹ lakh vs crore)
- Point-in-time storage: publication dates, versioned restatements, "what did we know on date D?"
- Deterministic ratio and red-flag engines; unit-tested against hand calculations
- Valuation code: multiples vs history/peers; DCF mechanics; sensitivity tables; assumption provenance
- Number whitelisting: an LLM's output may only contain numbers that exist in the computed facts (validate by extraction + matching)
- Long-running workflows: stage state machines, checkpoints/resume, budgets, progress events to the client

**Prove it**

- [ ] Compute ROE, ROCE, debt/equity and free cash flow from one annual report by hand, then in code; match them
- [ ] Write a validator that fails a generated paragraph containing a number not in the fact set
- [ ] Build a 3-stage toy workflow that survives a crash mid-run and resumes from the last checkpoint

**Interview questions**

- [ ] How do you make an LLM-generated financial report auditable?
- [ ] How would you store financial data so a backtest never sees restated numbers it couldn't have known?

### Part 5 — Done when

- [ ] Policy versioning + reproducible plan demo committed
- [ ] LP with binding constraints, bootstrap simulation and explainable ranking each have tests
- [ ] One offer document processed end to end with validated, cited numbers
- [ ] Number-whitelist validator and resumable toy workflow committed

---

# Part 6 — Rust (parallel track)

> Powers `project.md` Phase 1.5 (replay simulator), Phases 8/9.5 ADV (PyO3 kernels) and Phase 12 (real-time engine). Run R1 alongside Phase 1.5, R2 before any kernel work, R3 before Phase 12.

## 6.1 R1 — Core language (alongside Phase 1.5)

**Concepts**

- Ownership, borrowing, lifetimes (the rules and _why_: no GC, no data races at compile time)
- `String` vs `&str`, `Vec<T>` vs slices, `Box`, `Rc`/`Arc`, `RefCell`/`Mutex`
- Enums + pattern matching; `Option` and `Result`; the `?` operator; `thiserror` (libraries) vs `anyhow` (binaries)
- Traits, generics, trait objects (`dyn Trait`) vs generics (monomorphisation) — like Python Protocols, but checked at compile time
- Iterators and closures; zero-cost abstractions
- Tooling: `cargo`, workspaces, `cargo fmt`, `cargo clippy -D warnings`, `cargo test`, `proptest`, `criterion`
- CLIs with `clap`; serialisation with `serde` / `serde_json`

**Prove it**

- [ ] Rewrite your Python `Bar`/`Tick` dataclasses as Rust structs with `serde`; round-trip JSON samples from `contracts/`
- [ ] Trigger and fix three borrow-checker errors on purpose; write one line each on what the compiler protected you from
- [ ] Property test: synthesised ticks always stay inside the bar's high/low

**Interview questions**

- [ ] Explain ownership and borrowing to a Python developer.
- [ ] Generics vs trait objects — when do you pick each?

## 6.2 R2 — Async Rust and Python interop (before kernel work / Phase 12 prep)

**Concepts**

- `async`/`await`, futures are lazy, the `tokio` runtime, tasks, `select!`, channels (bounded vs unbounded = backpressure!), cancellation and graceful shutdown
- Blocking inside async (same trap as Python's asyncio) → `spawn_blocking`
- Redis client usage, connection pooling, reconnect with backoff
- **PyO3 + maturin:** exposing a Rust function to Python, passing NumPy arrays, releasing the GIL for heavy work, building wheels
- Benchmarking honestly: warm-up, criterion statistics, comparing against vectorised NumPy (not against a Python loop)

**Prove it**

- [ ] Bounded channel between a fast producer and a slow consumer: implement block, drop-oldest and latest-only; measure each
- [ ] A PyO3 function computing a rolling mean over 10M values; compare with pandas `rolling().mean()` and record the result honestly

**Interview questions**

- [ ] How do bounded channels implement backpressure?
- [ ] When is moving Python code to Rust _not_ worth it?

## 6.3 R3 — Streaming services (before Phase 12)

**Concepts**

- Parsing binary protocols safely (byte order, lengths, bounds checks, fuzzing with `cargo fuzz` as ADV)
- Streaming windows with bounded memory (ring buffers, incremental mean/variance with Welford's algorithm)
- Observability in Rust: `tracing` spans and structured logs, metrics endpoints
- Leader election with a Redis lock + fencing token; reconnect storms and jitter
- Contract tests across languages; schema versioning

**Prove it**

- [ ] Incremental rolling z-score (Welford) matches a NumPy reference on random data (property test)
- [ ] Kill and restart the engine during a replay: no duplicate seq numbers, consumers recover

**Interview questions**

- [ ] Design a low-latency price-processing service. Where does the latency go?

### Part 6 — Done when

- [ ] Phase 1.5 replay CLI shipped with tests, benchmarks and clippy clean
- [ ] One PyO3 experiment with an honest benchmark write-up
- [ ] Welford-based streaming window passes its property tests

---

# Part 7 — Web Client Engineering (React, before W1)

> You already know React. This part covers what's specific to this app: auth, data fetching, real-time and security.

**Concepts**

- Generated API client from the OpenAPI schema; types shared with the future React Native app
- TanStack Query: caching, stale-while-revalidate, invalidation after mutations, optimistic updates (and why **not** for orders)
- SPA auth: access token in memory, refresh via an HttpOnly cookie, CSRF tokens, single-flight refresh when several requests fail with 401 at once
- Security: XSS and Content-Security-Policy, why tokens don't belong in localStorage, CORS, clickjacking headers
- Money in the browser: decimal parsing and formatting (₹ with Indian digit grouping), never JS floats for amounts
- WebSockets in the browser: tickets, reconnect with backoff + jitter, resume by seq, pausing when the tab is hidden
- Long-running jobs in the UI: progress via polling or server-sent events/WebSocket; cancel/resume
- PWA: manifest, service worker, offline shell, web push (permissions, subscription lifecycle)
- Accessibility and tables on small screens (comparison and dossier views)

**Prove it**

- [ ] Simulate 5 parallel requests hitting an expired access token; show exactly one refresh call happens
- [ ] Show that `0.1 + 0.2` breaks a ₹ total in JS; fix it with a decimal library
- [ ] Register a web push subscription and receive one test notification from the backend

**Interview questions**

- [ ] Cookies vs tokens for SPA auth — what attacks does each design defend against?
- [ ] How do you keep a live price screen correct after the laptop wakes from sleep?

### Part 7 — Done when

- [ ] Single-flight refresh, decimal handling and web push experiments committed
- [ ] W1 built on these patterns

---

## Resources (keep the list short)

| Area                | Resource                                                                                                                                  |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| Python              | _Fluent Python_ (2nd ed.) — data model, descriptors, metaclasses, concurrency chapters                                                    |
| Django              | Official docs: QuerySet API, database transactions, migrations, deployment checklist                                                      |
| Data systems        | DDIA (continue: ch 3, 11, 2, 4)                                                                                                           |
| AI foundations      | Karpathy's neural networks series (continue from micrograd)                                                                               |
| AI engineering      | Chip Huyen, _AI Engineering_ — evals, RAG, agents, production                                                                             |
| LLM security        | OWASP Top 10 for LLM Applications                                                                                                         |
| Agents              | LangGraph official docs (concepts section)                                                                                                |
| Data & ML           | _Python for Data Analysis_ (Wes McKinney) for pandas; `arch`, LightGBM and SHAP docs                                                      |
| Finance ML pitfalls | Marcos López de Prado, _Advances in Financial Machine Learning_ — chapters on labelling, purged cross-validation and backtest overfitting |
| Optimisation        | SciPy `linprog` docs; PuLP docs (intro examples)                                                                                          |
| Rust                | _The Rust Programming Language_ (the official book), the Tokio tutorial, the PyO3 user guide, _Rust for Rustaceans_ (later)               |
| Web client          | TanStack Query docs; OWASP cheat sheets (CSRF, XSS, CSP); MDN on service workers and the Push API                                         |

---

## Progress tracker

| Part | Module                                  | Concepts | Prove it | Interview Qs | Date done |
| ---- | --------------------------------------- | -------- | -------- | ------------ | --------- |
| 1    | 1.1–1.8 Python                          | ☐        | ☐        | ☐            |           |
| 2A   | 2.1–2.5 Django core                     | ☐        | ☐        | ☐            |           |
| 2B   | 2.6–2.10 Django prod                    | ☐        | ☐        | ☐            |           |
| 3    | 3.0–3.2 LLM basics                      | ☐        | ☐        | ☐            |           |
| 3    | 3.3–3.4 RAG                             | ☐        | ☐        | ☐            |           |
| 3    | 3.5 Agents                              | ☐        | ☐        | ☐            |           |
| 3    | 3.6–3.9 Evals, prod, security, serving  | ☐        | ☐        | ☐            |           |
| 3    | 3.10 System design                      | ☐        | —        | ☐            |           |
| 4    | 4.1–4.3 Money maths, pandas, statistics | ☐        | ☐        | ☐            |           |
| 4    | 4.4–4.5 Models, ML in production        | ☐        | ☐        | ☐            |           |
| 5    | 5.1–5.3 Rules, optimisation, simulation | ☐        | ☐        | ☐            |           |
| 5    | 5.4–5.6 Ranking, ingestion, document AI | ☐        | ☐        | ☐            |           |
| 5    | 5.7 Fundamentals & research pipeline    | ☐        | ☐        | ☐            |           |
| 6    | R1 Rust core                            | ☐        | ☐        | ☐            |           |
| 6    | R2 Async Rust + PyO3                    | ☐        | ☐        | ☐            |           |
| 6    | R3 Streaming services                   | ☐        | ☐        | ☐            |           |
| 7    | Web client engineering                  | ☐        | ☐        | ☐            |           |
