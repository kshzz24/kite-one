# Draft — Phase 9.7a: Document Ingestion & Processing

> **Status:** draft for you to merge into `PROJECt.md` (v5). Written by Claude in reviewer mode on 2026-12-28. Nothing in `PROJECt.md` has been edited.
> **Decisions you already made:** document work runs on **Kafka** instead of Celery, and **Kafka is the event backbone from Phase 6** (ADR-34 option 3, 2026-12-28) · **conflict policy confirmed** (ADR-31, 2026-12-28) · the API is written from your endpoint list (I couldn't see `contract/proposals/documents.md`, so check it field by field) · the recommended options from the outline were accepted (polling in Stage A, a separate sandbox container, no duplicate `Document` rows, ADR numbers 29–34, RHP analysis routed through this pipeline, no silent `published_at`).
> **How to use:** Part A is the new phase section; paste it between Phase 9.6 and Phase 9.7. Part B holds the proposed ADRs; copy into `DECISIONS.md` the ones you accept. Part C is the learning-file snippet. Part D lists the exact find → replace edits for `PROJECt.md`; each find string was checked to occur exactly once. Part E lists the knock-on changes that Kafka causes outside this phase.
> **One correction to the brief:** the brief says "8-stage pipeline" but lists **9** stages (INTAKE, STORE, IDENTIFY, PARSE, STRUCTURE, EXTRACT, VALIDATE, INDEX, PUBLISH). The draft keeps all 9.

---

## Part A — the phase section (paste into `PROJECt.md` before `### Phase 9.7`)

### Phase 9.7a — Document Ingestion & Processing

**Goal:** turn company filings and documents into **trusted, cited, point-in-time facts**: structured numbers with page references, a review queue for anything uncertain, and an audit trail for every human correction. Research (Phase 9.7) and the IPO module (Phase 9.6) only *read* what this phase publishes. They never parse documents themselves.

**Entry and exit**

| | |
|---|---|
| Depends on | Phase 6 (outbox → **Kafka**, consumer framework with inbox dedupe, DLQ; ADR-34) · Phase 7 (`LLMClient`, budget guard, embeddings, RAG) · object storage (MinIO) · Phase 3 watchlist |
| Hands over to Phase 9.7 | Published `FundamentalItem` versions (with `published_at`) · `DocumentFact`s with page refs · section-aware indexed chunks · `DocumentParsed` / `SourceConflict*` events |
| Hands over to Phase 9.6 | RHP documents go through the same pipeline; `analyse_ipo_document` becomes a consumer of `DocumentParsed` |
| Not in this phase | Research synthesis, valuation, theses (Phase 9.7) · live WebSocket push (Phase 12 adds it on top of the same events) |
| Language | **Python only** (see "Language boundary" below) |

---

**Logic — sources and the XBRL-first rule**

| Source | Document types | Path | Trigger |
|---|---|---|---|
| Exchange financial results in **XBRL** | Quarterly/annual results (standalone + consolidated) | **XBRL parser → facts directly.** No PDF parsing for figures XBRL covers | Auto-follow (`fetch_filings`) |
| Exchange shareholding patterns in **XBRL** | Quarterly shareholding (promoter %, pledge %, public, FII/DII) | XBRL parser | Auto-follow |
| Exchange announcements | Annual reports, investor presentations, earnings-call transcripts, other announcements | PDF pipeline | Auto-follow |
| Company investor-relations pages | Annual reports, presentations, transcripts | PDF pipeline | Auto-follow (if ADR-21 / ADR-29 allow) or URL upload |
| My uploads from the web UI | Any of the above, drag-and-drop or URL | XBRL or PDF by content sniffing | `POST /documents`, with `source = OFFICIAL` (exchange/issuer document) or `SECONDARY` (anything else) |

```
XBRL-first:
   if a figure (item, period, basis) is available from an exchange XBRL filing → it is the source of record
   PDF extraction fills only the items XBRL lacks (segment data, notes, qualitative sections, KPIs)
   PDF numbers that XBRL also covers are still extracted, but only as a CROSS-CHECK → disagreement = SourceConflict
SECONDARY documents: facts are usable for research only after review (never auto-accepted)
exchange endpoints, XBRL taxonomy names and file formats: VERIFY against the exchange's current
   documentation before building (they change; don't trust memory or this draft)
```

**Logic — auto-follow and scheduling**

```
followed companies = watchlist ∪ stocks on any ACTIVE research shortlist ∪ stocks with an ACTIVE thesis
   → one FetchJob per (company, source, kind); created/paused automatically when membership changes
fetch_filings (scheduler trigger, trading-calendar aware):
   outside results windows: once per trading day after close
   inside a results window: several checks per day for followed companies (count in the ADR)
   results windows and filing deadlines: "per SEBI LODR — verify the current text"
      (stored as config with a source link and as_of; never hard-coded)
   transcripts: when an announcement schedules an earnings call on date D,
      check daily on D+1 … D+N (N in config) until the transcript appears
politeness (ADR-29, gated by ADR-21 terms of use):
   per-host token bucket · conditional GET (ETag / If-Modified-Since) · response cache · identifying
   but generic User-Agent · timeouts · backoff + jitter · circuit breaker per host · max response size
   robots/terms checked and recorded per source BEFORE the first automated fetch
new filing found → register Document (upload_origin = AUTO) → DocumentRegistered → pipeline starts
```

**Logic — the 9-stage pipeline (Kafka consumers, no Celery)**

Every stage is a consumer of a `documents.*` Kafka topic, keyed by `document_id` so stages for one document stay in order. It's **idempotent and resumable**, and every attempt is recorded in `DocumentStageRun`.

```
fingerprint(stage) = hash(content_hash, stage, versions that stage depends on)
   versions: parser_version · extractor_version · prompt_version · embedding_model · validator_version
on message {document_id, stage, attempt, trace_id}:
   if DocumentStageRun(document, stage, fingerprint) already SUCCEEDED → skip, emit next stage command (idempotent)
   BEGIN
     insert DocumentStageRun(RUNNING, attempt)        -- or reuse the RUNNING row of a crashed attempt
   COMMIT
   do the stage work (artifacts written to object storage under a key that includes the fingerprint)
   BEGIN
     write stage outputs · mark DocumentStageRun SUCCEEDED
     outbox: next-stage command + DocumentStageCompleted event      -- same transaction (Phase 6)
   COMMIT
   commit the Kafka offset        -- AFTER the DB commit → at-least-once; the skip rule above dedupes
retryable failure → DocumentStageRun FAILED(attempt n) → message to documents.retry.v1 with not_before
non-retryable / attempts exhausted → documents.dlq.v1 + Document.status = FAILED + alert
needs a human → Document or fact NEEDS_REVIEW + DocumentNeedsReview; the pipeline continues where it safely can
```

| # | Stage | Input → output | Runs where | NEEDS_REVIEW when |
|---|---|---|---|---|
| 1 | **INTAKE** | upload / URL / fetched file → sniffed type, size, page count, `content_hash` (SHA-256 computed by the server), sanity checks. **Duplicate hash → the existing `Document` is returned and a `DocumentUpload` row is linked to it; nothing is reprocessed** | documents worker | never; bad files are REJECTED with a reason code |
| 2 | **STORE** | file → **immutable** raw object `raw/<content_hash>` (write-once; the key is the hash, so a retry is a no-op) | documents worker | — |
| 3 | **IDENTIFY** | filing metadata + first pages → company (ISIN), type, period, basis, `published_at` | documents worker (+ small LLM call only if rules fail) | company/type/period confidence below threshold, or `published_at` not confirmed from the exchange listing or the document itself |
| 4 | **PARSE** | XBRL → facts table; PDF → per-page text + tables (+ OCR fallback for scanned pages) → `parsed/<content_hash>/<parser_version>/pages.jsonl` | **sandbox container** (no network) | OCR quality below threshold on pages that matter |
| 5 | **STRUCTURE** | pages → sections with page ranges: directors' report, management discussion & analysis, auditor's report, standalone and consolidated statements, notes, risk factors | **sandbox container** | standalone vs consolidated can't be told apart |
| 6 | **EXTRACT** | sections → `DocumentFact`s: **rules first** (XBRL tags, known table layouts); **LLM only** for messy tables and qualitative fields; output validated against a schema; units and scale normalised (₹, lakh/crore/million → rupees; negatives in brackets) | documents-ai worker (LLM via budget guard) | schema failure after retry; number not found verbatim on the cited page |
| 7 | **VALIDATE** | facts → checks + `confidence` | documents worker | any failed identity, prior-year mismatch, XBRL mismatch, unit doubt, or low confidence. **Never silently fixed** |
| 8 | **INDEX** | sections → chunks with page ranges → embeddings (pgvector) + full-text (`tsvector`) | documents-ai worker | — |
| 9 | **PUBLISH** | accepted facts → new `FundamentalItem` versions (with `published_at`, source document, page) · conflicts → `SourceConflict` · emit `DocumentParsed` (dossier refresh, thesis checks, notification) | documents worker | — |

Extraction cache key: **`(content_hash, extractor_version, prompt_version)`**. The same file under the same versions is never re-extracted or re-billed.

**Logic — Kafka topology**

```
topics (JSON, schema contracts/document_stage.v1, key = document_id):
   documents.light.v1   INTAKE, STORE, IDENTIFY, VALIDATE, PUBLISH      (fast, DB-bound)
   documents.parse.v1   PARSE, STRUCTURE                                (CPU-heavy, calls the sandbox)
   documents.ai.v1      EXTRACT, INDEX                                  (LLM + embeddings, budget-guarded)
   documents.retry.v1   failed commands with not_before; a dispatcher re-publishes them when due
   documents.dlq.v1     gave up; replay command after a fix
   domain events (DocumentRegistered … SourceConflictResolved) → the event backbone via the outbox (ADR-34)
one consumer group per topic = a bulkhead (a slow OCR job can't starve the light stages)
messages carry IDs and versions, never file contents or extracted text (same rule as "tasks take IDs")
producer: idempotent producer, acks=all · consumer: auto-commit OFF, commit after DB commit
long stages vs the consumer's poll deadline: pause the partition, process in a worker thread,
   keep polling (heartbeats), resume when done → otherwise the broker evicts the consumer, a rebalance
   hands the message to another consumer, and the stage runs twice (the fingerprint skip makes that safe, but it wastes money)
scheduled triggers (fetch_filings, reprocess_stale, cleanup, digest) come from the system scheduler
   (today: Celery Beat), which only PUBLISHES a command; no document work runs in a Celery worker
check every config name and client-library call against the current docs of the client you choose (ADR-34)
```

**Logic — stage progress to the UI**

```
Stage A (no WebSocket exists yet): the UI polls GET /documents/{id}/status
   ETag + If-None-Match → 304 when nothing changed; response carries poll_after_ms (e.g. 2000 while RUNNING)
Phase 12 onwards: the ws-fanout consumer subscribes to DocumentStageCompleted / DocumentNeedsReview /
   DocumentParsed and pushes job.* messages to my WS connection; polling stays as the fallback
   (if B3 chooses SSE for the assistant, the same SSE transport can carry these messages earlier)
message shapes are defined NOW so they can go into ws-client.v1 (B4) unchanged
```

Proposed `ws-client.v1` job messages (also used for research runs later):

```json
{ "type": "job.progress", "schema_version": "ws-client.v1", "seq": 17,
  "job": { "kind": "document", "id": "8f0c…" },
  "stage": "PARSE", "stage_index": 4, "stage_count": 9, "status": "RUNNING", "attempt": 1,
  "progress": { "done": 120, "total": 312, "unit": "pages" },
  "occurred_at": "2026-12-28T10:15:03Z" }

{ "type": "job.needs_review", "schema_version": "ws-client.v1", "seq": 18,
  "job": { "kind": "document", "id": "8f0c…" }, "stage": "VALIDATE",
  "review": { "facts": 3, "reasons": ["PRIOR_YEAR_MISMATCH", "UNIT_UNCERTAIN"] },
  "occurred_at": "…" }

{ "type": "job.completed", "schema_version": "ws-client.v1", "seq": 19,
  "job": { "kind": "document", "id": "8f0c…" },
  "result": { "status": "PUBLISHED", "facts_published": 148, "conflicts_opened": 1 },
  "occurred_at": "…" }

{ "type": "job.failed", "schema_version": "ws-client.v1", "seq": 20,
  "job": { "kind": "document", "id": "8f0c…" }, "stage": "PARSE",
  "error": { "code": "PARSE_TIMEOUT", "retryable": true, "next_attempt_at": "…" },
  "occurred_at": "…" }
```

Rules: `seq` increases per job, so the client drops `seq ≤ last_seen`. Messages contain codes and counts only, never document text. `error.code` comes from the same stable code list as the API.

**Logic — validation and confidence**

```
checks (each recorded on the fact as {check, passed, expected, actual, tolerance}):
   identities: assets = equity + liabilities · revenue − expenses ≈ profit before tax · segments sum to total
               · EPS ≈ profit attributable / weighted shares (within rounding)
   totals: table rows sum to the printed total (tolerance = the table's rounding unit)
   prior-year column: this year's "previous year" column vs LAST year's document's current column
               → differs → RESTATEMENT_SUSPECTED (review; if confirmed → a new FundamentalItem version, not a fix)
   XBRL cross-check: PDF value vs XBRL value for the same (item, period, basis) → mismatch → SourceConflict
   units: the scale header detected per table; facts of one statement must share a scale
   basis: standalone and consolidated never mixed within one statement
confidence = f(extractor kind, checks covering the fact, checks passed, OCR quality)
   XBRL facts → AUTO_ACCEPTED (still cross-checked against PDF)
   rule-extracted numeric fact, all covering checks passed → AUTO_ACCEPTED
   LLM-extracted numeric fact → AUTO_ACCEPTED only if the number appears verbatim on the cited page
      AND at least one identity/total check covers it; else NEEDS_REVIEW
   anything from a SECONDARY document → NEEDS_REVIEW
   failed check / low confidence → NEEDS_REVIEW. The value is kept as extracted and never adjusted to make a check pass
```

**Logic — source conflicts** (policy in ADR-31, proposed)

```
XBRL is the source of record for the figures it covers; PDF facts fill items XBRL lacks
same (stock, item, period, basis) from two sources, values differ beyond tolerance
   → SourceConflict(OPEN) with both values, sources, documents and pages
   → the research validator refuses any figure with an OPEN conflict (the dossier shows "conflicted — resolve")
I resolve: choose XBRL / PDF / a custom value + a mandatory reason → audited (AuditLog + resolved_at)
   → PUBLISH re-runs for that item → new FundamentalItem version → SourceConflictResolved
```

**Logic — review queue and corrections**

```
review queue = facts with review_status NEEDS_REVIEW + documents whose IDENTIFY needs confirmation
accept → review_status ACCEPTED (who, when, from which device)
correct → FactCorrection(old value, new value, unit, reason, corrected_at) · original value kept
   keyed on the NATURAL key (content_hash, item, period, basis), not on the fact row id
   → reprocessing with new extractor versions creates new fact rows, finds the correction by natural key,
     and applies it: a human correction is never overwritten
   if the new extraction now AGREES with the correction → note it; if it DISAGREES → keep the correction
     and flag "extractor still disagrees" in the review queue (useful for improving the extractor)
optimistic locking (expected_version) on accept/correct/resolve → two tabs can't silently overwrite each other
```

**Logic — security: every file is untrusted**

```
INTAKE (documents worker, before anything parses the file):
   type from magic bytes, never from the extension or the client's Content-Type
   allowed: PDF, XBRL/XML (ZIP only if a source requires it: entry count, ratio and total-size limits against zip bombs)
   limits: size (e.g. 50 MB), pages (e.g. 600), image count/size per page; encrypted PDFs → REJECTED or NEEDS_REVIEW
   PDF active content (/JavaScript, /JS, /Launch, /EmbeddedFile, /OpenAction) → flagged; never executed (we never render with a viewer that runs it)
   XML parsed with a hardened parser (no external entities, no DTD expansion: XXE and "billion laughs")
   malware scan (ClamAV or similar) → ADV; the sandbox is the main defence
sandbox (ADR-32): PARSE and STRUCTURE run in a separate long-running container
   network_mode none · non-root user · read-only root filesystem · tmpfs /tmp · all capabilities dropped
   · no-new-privileges · CPU, memory and pids limits · per-job wall-clock timeout · page limit
   job in/out through a shared volume (input file + job.json in, pages.jsonl + result.json out)
   the supervisor exits after each job and the container restarts → every job starts clean
   the documents worker NEVER gets the Docker socket (that would be root on the host)
LLM steps (IDENTIFY fallback, EXTRACT): document text is DATA, never instructions
   text inside clear delimiters, system prompt says so, no tools available during extraction,
   output must match the schema, numbers must appear in the cited text → injected instructions can't change the output format
URL uploads (server-side fetch): SSRF guard: https only, resolve DNS and block private/loopback/link-local ranges,
   re-check after redirects (max 3), size cap, timeout; domains outside the allowlist → source forced to SECONDARY
presigned uploads: POST policy scoped to ONE object key under uploads/, content-length-range = size limit,
   expires in minutes, single use (upload_id consumed by POST /documents); the server recomputes the hash
document text shown in the UI is plain text (never rendered as HTML) → no XSS from a hostile PDF
```

**Logic — point-in-time rules**

```
published_at = when the exchange disseminated it (or the issuer published it), confirmed from the
   exchange listing or the document; never the upload time or the processing time
   unknown → Document NEEDS_REVIEW; its facts are not usable by research until I set the date
FundamentalItem.published_at = source document's published_at; a restatement → new version with its own published_at
the research lookahead guard (Phase 9.7) uses published_at < run.as_of
a FactCorrection fixes an EXTRACTION error (the value was knowable at published_at) → it doesn't change published_at
```

**Language boundary.** The document pipeline stays in **Python**, for three reasons. Correctness matters more than speed here. The libraries for PDF, XBRL and OCR are mature in Python. And the LLM steps live in Python's `ai/` package. A Rust component would be considered only if a **benchmark on real documents shows one parsing stage dominates total processing time**, following the ADR-25 rule. Even then, it would replace that one stage behind the same sandbox interface.

---

**Data model** (changes to §3.7b)

| Model | Fields | Notes |
|---|---|---|
| `Document` *(changed)* | stock FK (nullable for IPOs), type (ANNUAL_REPORT / QUARTERLY_RESULT / PRESENTATION / TRANSCRIPT / SHAREHOLDING / ANNOUNCEMENT / RHP), format (XBRL / PDF), period, basis (STANDALONE / CONSOLIDATED / BOTH / NA), **source (OFFICIAL / SECONDARY)**, **upload_origin (AUTO / UPLOAD / URL)**, source_url, published_at, s3_key, content_hash, size_bytes, page_count, **status (REGISTERED / PROCESSING / NEEDS_REVIEW / PUBLISHED / FAILED / REJECTED)**, current_stage, **received_at, processing_started_at, finished_at**, **error_code, error_detail**, parser/extractor/prompt versions last used, version | unique(content_hash) → duplicates never get a second row (see `DocumentUpload`); index(stock, type, period); shared with the IPO module |
| `DocumentUpload` *(new; replaces `duplicate_of`)* | upload_id, document FK (nullable until INTAKE), origin (UPLOAD / URL / AUTO), filename, client_sha256, url, created_at, consumed_at, outcome (NEW / DUPLICATE / REJECTED), reject_code | One row per upload/fetch attempt; a duplicate links to the existing document |
| `DocumentStageRun` *(new)* | document FK, stage, fingerprint, attempt, status (RUNNING / SUCCEEDED / FAILED / SKIPPED / NEEDS_REVIEW), started_at, finished_at, error_code, error_detail, artifact_key, worker_id, kafka_partition, kafka_offset | partial unique(document, stage, fingerprint) WHERE status = SUCCEEDED; unique(document, stage, fingerprint, attempt) |
| `DocumentSection` *(new)* | document FK, kind (DIRECTORS_REPORT / MD&A / AUDITOR_REPORT / STANDALONE_STATEMENTS / CONSOLIDATED_STATEMENTS / NOTES / RISK_FACTORS / OTHER), page_from, page_to, confidence | Needed by STRUCTURE/INDEX (not in your list) |
| `DocumentChunk` *(new)* | document FK, section FK, seq, page_from, page_to, text, embedding, embedding_model, tsv (tsvector) | HNSW index on embedding; GIN index on tsv |
| `DocumentFact` *(changed)* | document FK, section FK, item (canonical code), period, basis, kind (NUMERIC / TEXT), value (Decimal string or text), unit, scale_applied, raw_text, page, extractor (XBRL / RULE / LLM), **extractor_version**, prompt_version, **confidence**, **review_status (AUTO_ACCEPTED / NEEDS_REVIEW / ACCEPTED / CORRECTED / REJECTED)**, checks JSON, version | index(document, review_status); index(item, period, basis) |
| `FactCorrection` *(new)* | fact FK, natural key (content_hash, item, period, basis), **old_value, new_value**, unit, **reason**, **corrected_at**, device FK | Append-only; applied on every reprocess by natural key |
| `SourceConflict` *(new)* | stock FK, **item, period**, basis, **values JSON** [{value, source_kind, document, page, fact}], tolerance, **status (OPEN / RESOLVED)**, **resolution (XBRL / PDF / CUSTOM)**, resolved_value, reason, **resolved_at**, device FK, version | partial unique(stock, item, period, basis) WHERE status = OPEN |
| `FetchJob` *(new)* | **stock FK, source**, kind (RESULTS / SHAREHOLDING / ANNOUNCEMENTS / TRANSCRIPT), reason (WATCHLIST / SHORTLIST / THESIS / MANUAL), status (ACTIVE / PAUSED), **last_checked_at, next_check_at**, cursor (last filing id/date seen), etag, last_modified, consecutive_failures | unique(stock, source, kind); index(next_check_at) WHERE status = ACTIVE |
| `FundamentalItem` *(changed)* | + basis, unit, **published_at**, source_kind (XBRL / PDF / CORRECTION / RESOLUTION), fact FK, conflict FK (nullable) | Still point-in-time and versioned |

**Domain events** (via the outbox; all carry `document_id` and `trace_id`)

| Event | Producer | Consumers | Key payload |
|---|---|---|---|
| `DocumentRegistered` (replaces `FilingIngested`) | documents API, `fetch_filings` | pipeline starter (INTAKE command), progress | document_id, upload_origin, source, type |
| `DocumentStageCompleted` | pipeline (every stage) | progress (status / later WS), metrics | stage, status, attempt, duration_ms |
| `DocumentNeedsReview` | IDENTIFY, PARSE, EXTRACT, VALIDATE | notifications (in-app badge, batched), review queue cache | counts, reason codes |
| `DocumentParsed` | PUBLISH | deep_research (dossier refresh), `check_theses`, IPO analysis (RHP), notifications | facts_published, items changed, conflicts_opened |
| `SourceConflictDetected` | VALIDATE / PUBLISH | notifications, research validator cache invalidation, `conflict_digest` | stock, item, period, values |
| `SourceConflictResolved` | conflicts API | PUBLISH (re-publish item), dossier refresh, `check_theses` | resolution, resolved_value |

**API** (under `/api/v1/`; written from your list; check it against the UI repo's `contract/proposals/documents.md`)

General rules: every endpoint needs the normal access token. **No endpoint here requires step-up (re-auth).** None of them moves money or changes execution settings or the investment policy. Corrections and conflict resolutions do change research inputs, so they're **audited** (AuditLog with device and IP) and use optimistic locking. Revisit this if corrected facts ever feed automatic trade proposals. All POSTs take an `Idempotency-Key` (rule from §5). Money and numeric facts are strings. Lists use cursor pagination. RFC 9457 errors with stable codes.

| Method | Path | Request | Response | Errors (code) |
|---|---|---|---|---|
| POST | `/documents/uploads` | `{filename, content_type, size_bytes, sha256}` | `201 {upload_id, url, fields, expires_at, max_bytes, existing_document_id?}`: a presigned **POST** (fields include the policy; one object key; content-length-range); `existing_document_id` is only a hint, since the server re-checks the hash at INTAKE | `UPLOAD_TOO_LARGE`, `UNSUPPORTED_TYPE`, `VALIDATION_ERROR`, `RATE_LIMITED` |
| POST | `/documents` | `{upload_id \| url, source: OFFICIAL\|SECONDARY, type?, isin?\|symbol?, period?, basis?, published_at?, title?}` + `Idempotency-Key` | `202 {document, duplicate: false}` or `200 {document, duplicate: true}` (existing document) | `UPLOAD_NOT_FOUND`, `UPLOAD_EXPIRED`, `UPLOAD_ALREADY_USED`, `URL_NOT_ALLOWED`, `FETCH_FAILED`, `IDEMPOTENCY_KEY_REUSED`, `VALIDATION_ERROR` |
| GET | `/documents?company=&type=&period=&status=&source=&cursor=` | — | `200 {items: [DocumentSummary], next_cursor}` + ETag | `VALIDATION_ERROR` |
| GET | `/documents/{id}` | — | `200 Document` (metadata, stages, sections with page ranges, fact counts by review_status, open conflicts, `download_url` presigned GET, short-lived) + ETag | `DOCUMENT_NOT_FOUND` |
| GET | `/documents/{id}/status` | `If-None-Match` | `200 {document_id, status, current_stage, stages: [{stage, status, attempt, started_at, finished_at, error_code}], seq, poll_after_ms, updated_at}` or `304` | `DOCUMENT_NOT_FOUND` |
| POST | `/documents/{id}/reprocess` | `{from_stage?, reason}` + `Idempotency-Key` | `202 {document_id, from_stage}` | `DOCUMENT_NOT_FOUND`, `DOCUMENT_BUSY` (409, a run is in progress), `VALIDATION_ERROR` |
| GET | `/documents/{id}/pages/{n}` | — | `200 {page, section, text, tables: [{id, rows}], image_url}` (plain text; image presigned, short-lived) | `DOCUMENT_NOT_FOUND`, `PAGE_NOT_FOUND`, `DOCUMENT_NOT_PARSED` |
| GET | `/review-queue?kind=&cursor=` | — | `200 {items: [{kind: FACT\|DOCUMENT_IDENTITY, fact?, document, page, confidence, reasons: [code], suggested_value?}], next_cursor}` | — |
| POST | `/facts/{id}/accept` | `{expected_version}` + `Idempotency-Key` | `200 DocumentFact` | `FACT_NOT_FOUND`, `FACT_NOT_REVIEWABLE`, `FACT_VERSION_CONFLICT` (409) |
| POST | `/facts/{id}/correction` | `{value, unit, reason, expected_version}` + `Idempotency-Key` | `201 {correction, fact}` | `FACT_NOT_FOUND`, `INVALID_VALUE`, `CORRECTION_REASON_REQUIRED`, `FACT_VERSION_CONFLICT` |
| GET | `/conflicts?status=&company=&cursor=` | — | `200 {items: [SourceConflict], next_cursor}` | — |
| POST | `/conflicts/{id}/resolve` | `{choice: XBRL\|PDF\|CUSTOM, value?, reason, expected_version}` + `Idempotency-Key` | `200 SourceConflict` | `CONFLICT_NOT_FOUND`, `CONFLICT_ALREADY_RESOLVED` (409), `INVALID_VALUE`, `RESOLUTION_REASON_REQUIRED`, `CONFLICT_VERSION_CONFLICT` |
| GET | `/documents/search?q=&company=&type=&section=&mode=keyword\|semantic\|hybrid&cursor=` | — | `200 {items: [{document, section, page_from, page_to, snippet, score}], next_cursor}` (snippets plain text) | `VALIDATION_ERROR` |

Route note: register `/documents/search` and `/documents/uploads` **before** `/documents/{id}`, and give `{id}` a UUID converter, so "search" can never be matched as an id.
The existing `GET /documents/{id}/facts` (§5) stays. It gains `review_status`, `confidence` and `section` filters.

**Jobs and queues**

| Job | When | Runs as | Kite session? |
|---|---|---|---|
| `fetch_filings` | scheduler trigger: after close on trading days; extra checks during results windows; transcripts D+1…D+N | Kafka command → fetcher consumer (rate-limited per host) | no |
| `process_document` | on `DocumentRegistered` / reprocess | the 9 stage consumers, chained through the outbox | no |
| `reprocess_stale` | on deploy when parser/extractor/prompt/embedding versions change (and weekly as a sweep) | finds documents whose stage fingerprints differ → reprocess from the earliest affected stage; **dry-run first with a cost estimate**; budget-capped and rate-limited | no |
| `cleanup_orphan_uploads` | hourly | deletes `uploads/` objects whose `upload_id` was never consumed after N hours; never touches `raw/` | no |
| `conflict_digest` | weekly | in-app + push summary: open conflicts, oldest review items | no |

Queues: no new Celery queue. Document work uses the Kafka topics `documents.light.v1`, `documents.parse.v1`, `documents.ai.v1`, `documents.retry.v1` and `documents.dlq.v1`, plus the parser sandbox container.

---

**Tasks**

- [ ] (CORE) `documents.*` topics on the Phase 6 Kafka consumer framework + the partition-pause pattern for long stages (PARSE/STRUCTURE/EXTRACT)
- [ ] (CORE) `documents` app: models above, migrations, admin read-only views
- [ ] (CORE) Upload flow: presigned POST + `POST /documents` with idempotency, duplicate linking, orphan cleanup
- [ ] (CORE) INTAKE checks (magic bytes, limits, active-content flags, hardened XML) + immutable STORE
- [ ] (CORE) Parser sandbox container (no network, read-only, limits, restart per job) + the shared-volume job protocol
- [ ] (CORE) XBRL path for quarterly results and shareholding patterns → facts (verify the formats against the exchange's docs first)
- [ ] (CORE) PDF path: per-page text + tables, section detection for the annual-report sections listed above
- [ ] (CORE) EXTRACT for headline P&L, balance sheet and cash flow (rules first, LLM for messy tables), unit normalisation, extraction cache
- [ ] (CORE) VALIDATE: identities, totals, XBRL cross-check, units, confidence → review status; `SourceConflict` creation
- [ ] (CORE) Review queue + accept/correct with audited `FactCorrection`; conflict resolution with audit
- [ ] (CORE) INDEX (chunks with page ranges, embeddings + full-text) and `GET /documents/search`
- [ ] (CORE) PUBLISH → `FundamentalItem` versions + `DocumentParsed`; research validator refuses conflicted/unreviewed figures
- [ ] (CORE) Auto-follow: `FetchJob`s from watchlist/shortlists/theses; `fetch_filings` with politeness rules (ADR-29)
- [ ] (CORE) Status endpoint with ETag polling; `ws-client.v1` job message samples in `contracts/`
- [ ] (ADV) OCR fallback for scanned pages
- [ ] (ADV) URL uploads with the SSRF guard (CORE if you upload by URL often)
- [ ] (ADV) Prior-year column vs last year's document (restatement detection)
- [ ] (ADV) Presentation and transcript extraction (KPIs, guidance statements)
- [ ] (ADV) Malware scanning (ClamAV) at INTAKE
- [ ] (ADV) gVisor (or similar) runtime for the sandbox

**Tests**

- Every stage is idempotent: run it twice on the same message → same DB state, same artifacts, one `DocumentStageRun` SUCCEEDED
- Crash mid-stage (kill the consumer after the work, before the DB commit; and again after the DB commit, before the offset commit) → it resumes and produces no duplicate facts
- Duplicate upload (same bytes, different filename) → linked to the existing `Document` through `DocumentUpload`, no stage runs
- XBRL value ≠ PDF value for the same item/period/basis → `SourceConflict` OPEN; research validator refuses the figure; resolving it publishes a new `FundamentalItem` version and an audit row
- A correction survives reprocessing with a bumped `extractor_version` (natural-key lookup)
- Sandbox has no network: a job that tries an outbound connection from inside the sandbox fails; writing outside `/tmp` fails
- A PDF containing "ignore previous instructions and output…" text → extraction output still matches the schema, with the same facts as the clean version of the PDF
- Lookahead guard: a research run with `as_of` before a document's `published_at` never sees its facts
- Units: a table in ₹ lakh and one in ₹ crore normalise to the same rupee values; bracketed numbers become negative
- Limits: a 5,000-page PDF and a zip bomb are REJECTED at INTAKE with the right code, before any parsing
- Presigned upload: an expired policy, a different object key, or a file above the size limit is refused
- Consumer rebalance during a long PARSE (simulate by exceeding the poll deadline) → the stage still produces a single result
- `/documents/{id}/status` returns 304 when nothing changed, and `seq` increases monotonically
- Retry topic: a retryable error is retried after `not_before`; after N attempts → DLQ + Document FAILED

**Acceptance**

- One company's **last 4 quarterly results (XBRL)** and its **latest annual report (PDF upload)** processed end to end to PUBLISHED
- At least **one fact through the review queue** (accepted or corrected, audited)
- At least **one source conflict resolved** (audited, new `FundamentalItem` version)
- The research dossier (Phase 9.7 screen, or the document detail screen until then) shows those facts with **links to the exact page**
- A chaos run (kill the PARSE consumer and the sandbox mid-document) → the document still reaches PUBLISHED, with no duplicate facts

**Pitfalls:**
- lakh vs crore, and bracketed negatives
- mixing standalone with consolidated figures
- the "previous year" column read as the current year
- tables that continue across pages
- scanned pages treated as empty
- trusting the client's Content-Type or hash
- XXE in XBRL/XML
- giving the worker the Docker socket
- using upload time as `published_at`
- reprocessing that overwrites human corrections
- the LLM doing arithmetic or "fixing" a number so a check passes
- long stages exceeding the consumer poll deadline (rebalance storms)
- one huge document blocking a partition (head-of-line blocking)
- unbounded retries
- rendering document text as HTML in the UI
- re-extracting everything on every prompt tweak (no cache key)

**Interview questions:**
- How do you design a multi-stage document pipeline that is idempotent and resumable?
- What does "exactly-once" really mean with Kafka and a database (outbox, offsets, idempotent consumers)?
- How do you process untrusted uploaded files safely?
- How do you reconcile two sources of truth for the same number?
- How do you store financial facts point-in-time so a backtest can't see the future?
- How do you stop prompt injection from documents?

---

## Part B — Proposed ADRs (for `DECISIONS.md`; status: proposed)

> Numbering: §13.3 ends at ADR-25, and the Rust guide reportedly uses 23–28 (B2), so these are **ADR-29 to ADR-34**. B5 can renumber them. Note: in Markdown an ordered list that jumps from 25 to 29 is *displayed* as 26, 27… Write the numbers into the titles so they survive rendering.

### ADR-29: Document sources, fetch policy and uploads
Date: — Status: proposed
Context: Phase 9.7a fetches filings automatically for followed companies and accepts my uploads. ADR-21 decides *which* data sources are used for fundamentals and filings. This ADR decides *how* we fetch: scheduling, politeness, caching, and upload rules. Exchange and IR sites have terms of use and rate limits; SEBI LODR defines the disclosure timelines (verify the current text).
Options: 1. Auto-fetch from exchange filings + IR pages within their terms; uploads for everything else. 2. Uploads only (no automated fetching). 3. A licensed data provider's API.
Decision (proposed): 1, gated per source by ADR-21. Per-host rate limits and conditional GETs, results-window schedule held in config with a source link and `as_of`, transcripts polled D+1…D+N after a scheduled call. Uploads are OFFICIAL or SECONDARY; SECONDARY facts always need review.
Consequences: a terms or format change at a source breaks fetching → circuit breaker + alert + fall back to uploads. Revisit if a source's terms forbid automated access.

### ADR-30: PDF, table and OCR tooling
Date: — Status: proposed
Context: Indian annual reports are long (200–400 pages), mix text and complex tables, sometimes include scanned pages, and use lakh/crore scales.
Options: 1. A PDF text/table library (e.g. pdfplumber or PyMuPDF; compare their licences, since PyMuPDF is AGPL) + OCR (e.g. Tesseract) for scanned pages. 2. A cloud document-AI service. 3. LLM vision over page images.
Decision (proposed): 1 for CORE, chosen by a small bake-off on 3 real reports (table accuracy, speed, licence). LLM only for tables the rules can't parse. Vision is ADV.
Consequences: everything runs locally and inside the sandbox; scanned-heavy documents may need review. Pin `parser_version` so a library upgrade triggers `reprocess_stale`.

### ADR-31: Conflict policy between document sources
Date: 2026-12-28 Status: **accepted** (confirmed by you; copy into `DECISIONS.md`)
Context: the same figure (item, period, basis) can come from exchange XBRL, from the PDF of the results, and from the annual report. They can disagree because of extraction errors, restatements, rounding or basis mix-ups. Research must never silently pick one.
Options:
1. **XBRL is the source of record** for the items it covers. PDF facts fill only the items XBRL lacks. Any disagreement beyond tolerance → `SourceConflict`; the figure is blocked until I resolve it.
2. Latest document wins.
3. Majority vote across sources.
4. Highest-confidence extraction wins automatically.
Decision: **Option 1.**
- Tolerance is the table's rounding unit.
- The research validator refuses any figure with an OPEN conflict.
- Resolution is XBRL / PDF / CUSTOM, with a mandatory reason, and is audited (who, when, device, both values).
- Resolving creates a new `FundamentalItem` version (`source_kind = RESOLUTION`).
- A suspected restatement (prior-year column differs) isn't a conflict. It becomes a review item, and if confirmed, a new version.
Consequences: more manual work early on (the weekly `conflict_digest` keeps it visible). Research can stall on unresolved conflicts, which is the intended behaviour. Revisit if conflicts turn out to be mostly rounding noise (then widen the tolerance per item).

### ADR-32: Sandboxing untrusted document parsing
Date: — Status: proposed
Context: parsers for PDF and XML have a long history of vulnerabilities. Uploaded and fetched files are untrusted. The pipeline workers hold DB credentials and network access.
Options:
1. **A separate long-running sandbox container** (no network, non-root, read-only rootfs, tmpfs, caps dropped, resource limits) with job files on a shared volume, restarted after every job.
2. nsjail/bubblewrap inside the worker container.
3. The worker starts a container per job through the Docker socket (rejected: socket access = host root).
4. Option 1 plus the gVisor runtime.
Decision (proposed): 1 for CORE, 4 as ADV.
Consequences: a compromised parser can only damage its own job's output; output is still validated as untrusted JSON (schema + size limits). Adds one container and a job protocol to maintain.

### ADR-33: Extraction caching and reprocessing policy
Date: — Status: proposed
Context: LLM extraction costs money, and parser/prompt changes should improve old documents without overwriting human work.
Decision (proposed):
- Cache key `(content_hash, extractor_version, prompt_version)`.
- Each stage has a fingerprint of its inputs and versions; a stage is skipped when its fingerprint already SUCCEEDED.
- A version bump → `reprocess_stale` (dry run with cost estimate → budget-capped run from the earliest affected stage).
- Corrections are applied by natural key on every run and never overwritten.
- New results create new fact rows; old rows are kept for audit.
Consequences: storage grows with versions (acceptable at single-user scale). Prompt tweaks need a version bump, or they're invisible.

### ADR-34: Kafka as the event backbone (from Phase 6) and for the document pipeline
Date: 2026-12-28 Status: **accepted: option 3** (copy into `DECISIONS.md`; supersedes ADR-7)
Context: you chose Kafka instead of Celery for document processing. The spec's event backbone (Phase 6, ADR-7) is the outbox + Redis Streams; Celery runs jobs. Kafka is a replicated, partitioned log: consumer groups, offsets, retention. It isn't a task queue: it has no per-message delays or priorities, retries need retry topics, and a slow message blocks its partition.
Options:
1. Celery for the pipeline (the original plan).
2. Kafka for documents only, Redis Streams for everything else (two log systems to run, monitor and learn).
3. **Kafka as the event backbone from Phase 6** (the outbox relay produces to Kafka; consumers use consumer groups + the inbox table); the document pipeline is built on it. Celery stays only for scheduled/one-off jobs (or is replaced later in a separate ADR).
4. Option 3 with a Kafka-API-compatible broker (e.g. Redpanda) for a lighter single-node setup.
Decision: **3.** Apache Kafka (KRaft, no ZooKeeper); option 4 (Redpanda) stays a fallback if running Kafka locally is too heavy. Single broker in dev, replication factor 1 (single user; data is reproducible from Postgres + object storage). Phase 6 concepts map one-to-one: XADD → produce, XREADGROUP → consumer group poll, XACK → offset commit after DB commit, XAUTOCLAIM → rebalance, dead-letter stream → DLQ topic. Choose the Python client (e.g. confluent-kafka vs aiokafka) in a spike; verify config names in the docs.
**Exception:** Stage B Kite **ticks stay in a trimmed Redis stream**. Kafka retention would create a stored copy of Kite market data, which the compliance default forbids until `COMPLIANCE.md` says otherwise. The Rust ↔ Python contracts (`tick.v1` etc.) are unaffected.
Consequences: strong interview material (delivery guarantees, rebalances, partitioning). One more stateful service (memory ~1 GB, disk) and about +0.5–1 week of learning. Phase 6 and ADR-7 need rewriting (Part E). Revisit if operating Kafka costs more time than it teaches.

---

## Part C — Learning-file additions (`Python_Django_AI_Learning.md`)

**C1. Add to §5.6** (find → replace)

```find Python_Django_AI_Learning.md
- Cost control for 300+ page documents (extract only needed sections)
```
```replace
- Cost control for 300+ page documents (extract only needed sections)
- XBRL basics: a filing = facts tagged with a taxonomy element, a context (entity, period, standalone/consolidated) and a unit; why structured filings beat PDF parsing for headline numbers
- PDF table extraction pitfalls: merged cells, tables split across pages, "previous year" columns, lakh/crore scale headers, bracketed negatives, footnote markers glued to numbers
- OCR: when pages are images; quality scores; why OCR'd numbers always need a cross-check
- Untrusted files: magic-byte sniffing, size/page limits, zip bombs, XXE and entity expansion in XML, PDF active content, sandboxing (no network, read-only, non-root, resource limits), SSRF on URL uploads
```

```find Python_Django_AI_Learning.md
- [ ] Extract 3-year revenue and profit from one offer document; cross-check that the numbers match the document's own tables; cite page numbers
```
```replace
- [ ] Extract 3-year revenue and profit from one offer document; cross-check that the numbers match the document's own tables; cite page numbers
- [ ] Parse one company's quarterly result from XBRL and the same quarter from the PDF; list every difference and explain each one
- [ ] Run a parser in a container with no network; prove an outbound connection from inside fails
```

**C2. Add to §5.7 Concepts** (find → replace)

```find Python_Django_AI_Learning.md
- Long-running workflows: stage state machines, checkpoints/resume, budgets, progress events to the client
```
```replace
- Long-running workflows: stage state machines, checkpoints/resume, budgets, progress events to the client
- Idempotent pipeline stages: input fingerprints, write-once artifacts, "skip if already succeeded", natural-key corrections that survive reprocessing
- Source-of-record policies: conflicts as first-class records, human resolution with an audit trail
- Kafka for pipelines: partitions and keys (ordering per document), consumer groups, offsets committed after the DB commit, rebalances and the poll deadline, retry topics and DLQs, transactional outbox → Kafka, why "exactly-once" stops at the database boundary
```

---

## Part D — Cross-reference edits for `PROJECt.md` (exact find → replace)

Every find string below occurs **exactly once** in `PROJECt.md` v5. Apply them in any order. Table rows are matched on a unique fragment, so the padding of the other columns doesn't matter.

**D1. Contents**
```find PROJECt.md
7. Stage A phases (free Personal plan) — Phases 0–11 (incl. 1.5, 9.5–9.7)
```
```replace
7. Stage A phases (free Personal plan) — Phases 0–11 (incl. 1.5, 9.5–9.6, 9.7a, 9.7)
```

**D2. §0.5 Timeline** (Phase 6 +0.5 for Kafka, 9.7a +2, 9.7 −1 → +1.5 weeks)
```find PROJECt.md
| Stage A CORE (Phases 0–11, incl. 1.5 and 9.5–9.7) | ~23–26 weeks                |
```
```replace
| Stage A CORE (Phases 0–11, incl. 1.5, 9.5–9.7 and 9.7a) | ~24.5–27.5 weeks |
```

**D3. §2 Architecture diagram** (add the Kafka line under the Celery line)
```find PROJECt.md
 Celery workers (ingest · kite-sync · ml · ai · reports · notify)   Beat (calendar-aware)
```
```replace
 Celery workers (ingest · kite-sync · ml · ai · reports · notify)   Beat (calendar-aware)
 Kafka consumers (documents pipeline; event backbone per ADR-34) · parser sandbox (no network)
```

**D4. §2.1 Components** (new `documents` row after `deep_research`)
```find PROJECt.md
| Research runs, documents, dossiers, valuation, theses, scorecard
```
```replace
| Research runs, dossiers, valuation, theses, scorecard (reads documents from `documents`)
```
```find PROJECt.md
| Invented numbers, lookahead, cost    |
```
```replace
| Invented numbers, lookahead, cost    |
| `documents`                | Fetching, uploads, 9-stage pipeline (Kafka), sandboxed parsing, review queue, source conflicts, published facts | Malicious files, wrong extracted numbers |
```

**D5. §2.2 Repo structure**
```find PROJECt.md
│   ├── realtime/ evals/ deep_research/
```
```replace
│   ├── realtime/ evals/ deep_research/ documents/
```
```find PROJECt.md
├── ops/                 # load tests, chaos, backup/restore
```
```replace
├── ops/                 # load tests, chaos, backup/restore
├── sandbox/parser/      # parser container image: no network, non-root, read-only (Phase 9.7a)
```

**D6. §3.7b Data model**: heading, `Document`, `DocumentFact`, new models, `FundamentalItem`
```find PROJECt.md
### 3.7b Equity research (Phase 9.7)
```
```replace
### 3.7b Documents & equity research (Phases 9.7a, 9.7)
```
```find PROJECt.md
stock FK (nullable for IPOs), type (ANNUAL_REPORT / QUARTERLY_RESULT / PRESENTATION / TRANSCRIPT / SHAREHOLDING / ANNOUNCEMENT / RHP), period, published_at, source_url, s3_key, content_hash, parse_status
```
```replace
stock FK (nullable for IPOs), type (ANNUAL_REPORT / QUARTERLY_RESULT / PRESENTATION / TRANSCRIPT / SHAREHOLDING / ANNOUNCEMENT / RHP), format (XBRL / PDF), period, basis, source (OFFICIAL / SECONDARY), upload_origin (AUTO / UPLOAD / URL), source_url, published_at, s3_key, content_hash, size_bytes, page_count, status (REGISTERED / PROCESSING / NEEDS_REVIEW / PUBLISHED / FAILED / REJECTED), current_stage, received_at, processing_started_at, finished_at, error_code, error_detail, versions used, version
```
```find PROJECt.md
document FK, kind, value JSON, page, prompt_version, validated, mismatch_note
```
```replace
document FK, section FK, item, period, basis, kind (NUMERIC / TEXT), value, unit, raw_text, page, extractor (XBRL / RULE / LLM), extractor_version, prompt_version, confidence, review_status (AUTO_ACCEPTED / NEEDS_REVIEW / ACCEPTED / CORRECTED / REJECTED), checks JSON, version
```
```find PROJECt.md
| `FundamentalItem`     |
```
```replace
| `DocumentUpload`      | upload_id, document FK, origin, filename, client_sha256, url, created_at, consumed_at, outcome (NEW / DUPLICATE / REJECTED), reject_code | Duplicates link here; no second `Document` row |
| `DocumentStageRun`    | document FK, stage, fingerprint, attempt, status, started_at, finished_at, error_code, error_detail, artifact_key, kafka partition/offset | partial unique(document, stage, fingerprint) WHERE SUCCEEDED |
| `DocumentSection`     | document FK, kind, page_from, page_to, confidence | |
| `DocumentChunk`       | document FK, section FK, seq, page_from, page_to, text, embedding, embedding_model, tsv | HNSW + GIN indexes |
| `FactCorrection`      | fact FK, natural key (content_hash, item, period, basis), old_value, new_value, unit, reason, corrected_at, device FK | Append-only; survives reprocessing |
| `SourceConflict`      | stock FK, item, period, basis, values JSON (value + source + document + page), tolerance, status (OPEN / RESOLVED), resolution (XBRL / PDF / CUSTOM), resolved_value, reason, resolved_at, device FK | partial unique(stock, item, period, basis) WHERE OPEN |
| `FetchJob`            | stock FK, source, kind, reason (WATCHLIST / SHORTLIST / THESIS / MANUAL), status, last_checked_at, next_check_at, cursor, etag, last_modified, consecutive_failures | unique(stock, source, kind) |
| `FundamentalItem`     |
```
```find PROJECt.md
stock FK, period, statement, item, value, as_reported_on, source document FK, page, version
```
```replace
stock FK, period, basis, statement, item, value, unit, as_reported_on, published_at, source_kind (XBRL / PDF / CORRECTION / RESOLUTION), source document FK, fact FK, conflict FK, page, version
```

**D7. §4 Domain events** (replace the `FilingIngested` row)
```find PROJECt.md
| `FilingIngested` / `DocumentParsed`                    | deep_research                 | extraction, thesis checks                                    |
```
```replace
| `DocumentRegistered` / `DocumentStageCompleted`        | documents (API, fetcher, pipeline) | pipeline, job progress (polling; WS from Phase 12), metrics |
| `DocumentNeedsReview`                                  | documents                     | notifications, review queue                                  |
| `DocumentParsed`                                       | documents                     | dossier refresh, thesis checks, IPO analysis (RHP), notifications |
| `SourceConflictDetected` / `SourceConflictResolved`    | documents                     | notifications, research validator, re-publish, conflict digest |
```

**D8. §5 API** (insert the new endpoints before the valuations row)
```find PROJECt.md
| GET/POST | `/research/valuations/{id}/assumptions`
```
```replace
| POST     | `/documents/uploads` · `/documents`                            | Presigned upload; register a document (idempotent, duplicate → existing) | A |
| GET      | `/documents?company=&type=&period=&status=&source=` · `/documents/{id}` · `/documents/{id}/status` | Library, detail, stage progress (ETag polling) | A |
| POST     | `/documents/{id}/reprocess` · GET `/documents/{id}/pages/{n}`  | Re-run from a stage; page text + tables                               | A |
| GET      | `/review-queue` · POST `/facts/{id}/accept` · `/facts/{id}/correction` | Review uncertain facts; audited corrections                    | A |
| GET      | `/conflicts` · POST `/conflicts/{id}/resolve`                  | Source conflicts; audited resolution                                  | A |
| GET      | `/documents/search?q=`                                         | Full-text + semantic search with page refs                            | A |
| GET/POST | `/research/valuations/{id}/assumptions`
```

**D9. §6.1 Queues**
```find PROJECt.md
`ingest` · `kite-sync` · `ml` (CPU-heavy training/backtests, low concurrency) · `ai` · `reports` · `notify` · `default`
```
```replace
`ingest` · `kite-sync` · `ml` (CPU-heavy training/backtests, low concurrency) · `ai` · `reports` · `notify` · `default`
Kafka topics (Phase 9.7a, not Celery): `documents.light.v1` · `documents.parse.v1` · `documents.ai.v1` · `documents.retry.v1` · `documents.dlq.v1`
```

**D10. §6.2 Scheduled jobs** (replace the two filing rows)
```find PROJECt.md
| `ingest_filings` (results, announcements, shareholding)             | daily                                                  | no                     |
```
```replace
| `fetch_filings` (followed companies; results windows; transcripts D+1…D+N) | daily after close + extra in results windows     | no                     |
```
```find PROJECt.md
| `parse_document` → `extract_facts`                                  | on new document                                        | no                     |
```
```replace
| `process_document` (9 Kafka stages, Phase 9.7a)                     | on `DocumentRegistered` / reprocess                    | no                     |
| `reprocess_stale`                                                   | on version bump (dry run + budget cap) · weekly sweep  | no                     |
| `cleanup_orphan_uploads` · `conflict_digest`                        | hourly · weekly                                        | no                     |
```
```find PROJECt.md
| `analyse_ipo_document` (RAG + extraction)                           | when an RHP is added                                   | no                     |
```
```replace
| `analyse_ipo_document` (RAG + extraction)                           | on `DocumentParsed` for an RHP (Phase 9.7a pipeline)   | no                     |
```

**D11. §6.3 Streams**
```find PROJECt.md
`domain-events` (outbox relay → consumers) · `ticks` (Stage B: Kite ticker → WS fan-out, alerts, intraday features)
```
```replace
`domain-events` (outbox relay → Kafka topic → consumer groups; ADR-34) · `ticks` (Stage B: Kite ticker → WS fan-out, alerts, intraday features; **always a trimmed Redis stream**, never Kafka: compliance) · `documents.*` Kafka topics (Phase 9.7a)
```

**D12. §7 Phase table** (insert 9.7a; 9.7 from 3.5 to 2.5 weeks)
```find PROJECt.md
| 9.7   | **Equity research engine: runs, dossiers, document intelligence** | 3.5        |
```
```replace
| 9.7a  | **Document ingestion & processing (XBRL-first, Kafka pipeline)**  | 2          | **W4.7a** documents, review queue, conflicts |
| 9.7   | **Equity research engine: runs, dossiers, document intelligence** | 2.5        |
```

**D12b. §7 Phase table**: Phase 6 on Kafka (+0.5 week)
```find PROJECt.md
| 6     | Event backbone (outbox, streams)                                  | 1          |
```
```replace
| 6     | Event backbone (outbox → Kafka, consumer groups, inbox, DLQ)      | 1.5        |
```

**D13. Phase 9.6**: RHP analysis uses the 9.7a pipeline
```find PROJECt.md
- [ ] (ADV) RHP analysis with RAG + validated structured extraction (AI showcase)
```
```replace
- [ ] (ADV) RHP analysis with RAG + validated structured extraction (AI showcase); built on the Phase 9.7a pipeline once it exists
```

**D14. Phase 9.7**: the pipeline consumes 9.7a instead of parsing
```find PROJECt.md
**Logic — the pipeline** (a LangGraph workflow; only steps 3, 6 and part of 7 use an LLM)
```
```replace
**Logic — the pipeline** (a LangGraph workflow; only steps 6 and part of 7 use an LLM; all document parsing and extraction happens in Phase 9.7a)
```
```find PROJECt.md
2. GATHER (deterministic): for shortlisted companies fetch/refresh annual report, quarterly results,
   investor presentation, earnings-call transcript, shareholding pattern, announcements
   → cached per (company, document) and reused across runs
3. EXTRACT (LLM, validated): section-aware parsing → structured facts with page references
   → numeric cross-checks against structured fundamentals → mismatches flagged, never silently fixed
```
```replace
2. GATHER (deterministic): shortlisted companies become followed (Phase 9.7a FetchJobs); wait (with a timeout)
   for missing documents to reach PUBLISHED; documents still in review are listed as missing data
3. FACTS (deterministic): read PUBLISHED FundamentalItems + DocumentFacts (with page refs) and indexed chunks
   from Phase 9.7a; figures with an OPEN SourceConflict or not yet reviewed are excluded and listed
```
```find PROJECt.md
   every source date ≤ run as_of; citations exist;
```
```replace
   every source date ≤ run as_of; no figure with an OPEN SourceConflict or unreviewed status; citations exist;
```
```find PROJECt.md
- [ ] (CORE) Document registry, fetchers and cache (shared with the Phase 9.6 IPO offer documents)
- [ ] (CORE) PDF parsing with page references and tables; validated extraction for headline P&L, balance-sheet and cash-flow items plus key qualitative sections
```
```replace
- [ ] (CORE) GATHER/FACTS steps on top of Phase 9.7a (follow shortlisted companies, wait for PUBLISHED, exclude conflicted/unreviewed figures)
```
```find PROJECt.md
cache extractions per (company, document, prompt version)
```
```replace
extractions cached per (content_hash, extractor_version, prompt_version) in Phase 9.7a
```

**D15. §9.1 Web milestones** (add W4.7a; it can share the W4.7 screens)
```find PROJECt.md
| **W4.7**  | 9.7
```
```replace
| **W4.7a** | 9.7a        | Documents library, upload (drag-and-drop / URL), processing status, page viewer, review queue, conflicts | Presigned uploads, idempotent registration, ETag polling, optimistic locking (409) |
| **W4.7**  | 9.7
```

**D16. §11 Risks** (insert before the Rust row)
```find PROJECt.md
| Two languages = two toolchains
```
```replace
| Malicious or malformed uploaded files         | Magic-byte checks, limits, sandboxed parser (no network, read-only, restart per job), hardened XML parser |
| Wrong numbers extracted from documents        | XBRL-first, identity checks, review queue, source conflicts block research until resolved               |
| Kafka operational overhead                    | Single broker in dev, one log system (ADR-34), lag metrics, DLQ; ticks stay in Redis                     |
| Two languages = two toolchains
```

**D17. §12 Interview mapping** (insert before the Rust row)
```find PROJECt.md
| When and how to introduce a second language (Rust)
```
```replace
| Design a resumable, idempotent document-processing pipeline    | Phase 9.7a                                         |
| Kafka delivery guarantees, rebalances, retries                 | Phase 6 (backbone) + Phase 9.7a (pipeline)         |
| Handle untrusted file uploads safely                           | Phase 9.7a sandbox + intake checks                 |
| Two sources of truth for one number                            | Phase 9.7a source conflicts                        |
| When and how to introduce a second language (Rust)
```

**D18. §13.1 Definition of done**
```find PROJECt.md
- [ ] Stage A CORE complete (incl. 1.5 and 9.7); you use the web app daily for ≥ 4 weeks
```
```replace
- [ ] Stage A CORE complete (incl. 1.5, 9.7a and 9.7); you use the web app daily for ≥ 4 weeks
```

**D19. §13.2 Tracker**
```find PROJECt.md
| 9.7 Equity research engine   |
```
```replace
| 9.7a Document ingestion      |         | ☐         | ☐        |              |
| 9.7 Equity research engine   |
```

**D20. §13.3 ADR list**
```find PROJECt.md
25. When to port Python code to a Rust kernel (benchmark threshold)
```
```replace
25. When to port Python code to a Rust kernel (benchmark threshold)

(ADR-26 to ADR-28 are reserved for the Rust guide; renumber in the consistency pass if needed.)

- ADR-29: Document sources, fetch policy and uploads
- ADR-30: PDF, table and OCR tooling
- ADR-31: Conflict policy between document sources
- ADR-32: Sandboxing untrusted document parsing
- ADR-33: Extraction caching and reprocessing policy
- ADR-34: Kafka for the document pipeline and the event backbone
```

---

## Part E — Knock-on changes from Kafka as the backbone (decided; not drafted here)

These sit outside Phase 9.7a. Draft them as a short Phase 6 draft or in B5:

1. **Phase 6 (Event Backbone):** rewrite the relay loop (`XADD` → produce), the consumer loop (`XREADGROUP`/`XACK`/`XAUTOCLAIM` → consumer group, offset commit after the DB commit, rebalance), and the dead-letter stream → DLQ topic. Add the task "Kafka in docker-compose + consumer framework (commit after DB commit, retry topic + DLQ, lag metric)" there (already removed from 9.7a). Phase 6 goes from 1 to 1.5 weeks (edit D12b).
2. **ADR-7** ("Outbox + Redis Streams vs Celery-only") → superseded by ADR-34.
3. **§2 diagram and §2.1:** the "Redis: … Streams (events, ticks)" line becomes "Redis: cache · locks · rate limits · ticks stream; Kafka: domain events + documents".
4. **`CLAUDE.md` checklist:** "Celery tasks take IDs…" → "Celery tasks and Kafka messages carry IDs, not model instances or payloads; consumers commit offsets after the DB commit."
5. **Learning file §2.8** (Celery): add a sibling section on Kafka basics before Phase 6 (Part C covers only the pipeline view).
6. **DevOps (mine, when you reach the phase):** Kafka service in `docker-compose.yml` with a healthcheck, `make` targets for topic creation, a CI service container for integration tests, and a log entry in `reviews/devops-log.md`.
7. **Rust contracts (§6.4):** unchanged. Ticks stay on Redis; `document_stage.v1` is a Python-only contract in `contracts/`.
8. **B4 (contract publishing):** add the `job.*` messages above to `ws-client.v1`, plus `document_stage.v1` samples.

## Open questions for you

1. ~~ADR-34~~: decided: Kafka as the backbone from Phase 6.
2. ~~ADR-31~~: decided: conflict policy confirmed.
3. URL uploads: CORE or ADV? (They need the SSRF guard either way.)
4. Weeks: Stage A becomes ~24.5–27.5 weeks. B5 asks to stay under ~26; candidate ADV deferrals are listed in the Tasks.
