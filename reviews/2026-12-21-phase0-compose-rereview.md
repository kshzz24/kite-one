## Review — Phase 0: Compose, Makefile, first integration test (re-review 5)
Verdict: CHANGES REQUESTED
Checks run:
- `make lint` ✅ · `make format-check` ✅ (18 files) · `make typecheck` ✅ (3 files, strict) · `uv lock --check` ✅
- `make test` ❌ → `1 failed, 1 passed`: `KeyError: 'DATABASE_URL'` in tests/integrations/test_postgres.py
- `docker compose ps` (your stack was already running; I didn't start or stop it): postgres healthy on `127.0.0.1:5433`, redis healthy on `127.0.0.1:6379`, minio up on `127.0.0.1:9000-9001`, minio-healthcheck healthy
- Image tags resolve: chainguard/minio:latest, curlimages/curl:8.12.1, redis:8-alpine
- Host ports: **a native Windows Postgres service (`postgres.exe`, PID 8464) listens on `0.0.0.0:5432`**

### Previous findings
- [MAJOR] ports on all interfaces → FIXED (all bound to 127.0.0.1)
- [MAJOR] MinIO image not resolvable → FIXED (Chainguard image + external curl health sidecar)
- [MAJOR] no `make up` → FIXED (`up -d --wait`, plus down/ps/logs)
- [MINOR] empty `.env.example` → FIXED
- [MINOR] probe file, pytest config, `.gitattributes`, README → still open

### Findings
[MAJOR] .env.example:14 vs docker-compose.yml:12 — `DATABASE_URL` points to port 5432, but the container is published on 5433
  Question: on your machine, what's listening on 127.0.0.1:5432? Which database would the test actually talk to if `DATABASE_URL` came straight from the example file?
  Why it matters: a native Windows Postgres service is on 5432 (probably why you moved the container to 5433). With the example URL, tests either fail with auth errors or, worse, pass against the wrong database. Later, migrations and test data land in a database you didn't mean to touch. Bug class: configuration drift between two sources of truth (connection target mismatch).
  Prove it: a test that asserts the connected server is the container, e.g. compare `SELECT version()` or `inet_server_port()`/`current_database()` with the expected values, or simply check that `vector` is *available* (`pg_available_extensions`). A native Postgres without pgvector would fail that check instead of failing in some unrelated way.
  Learn: "single source of truth" for config. Think about whether `DATABASE_URL` should be *derived* from the POSTGRES_* values rather than duplicated.

[MAJOR] tests/integrations/test_postgres.py:7 + Makefile:16 — `make test` fails: nothing puts `DATABASE_URL` into the test process's environment
  Question: Docker Compose reads `.env` automatically. Does pytest? Who is responsible for loading it, and is that what you want in CI, where there may be no `.env` file at all?
  Why it matters: on a fresh clone, `make up && make test` (the Phase 0 acceptance criterion) fails. The test also can't tell "DB not configured" apart from "DB broken", and both show up as a raw `KeyError`. Bug class: implicit environment dependency.
  Prove it: from a fresh terminal with no exported variables, `make up && make test` passes. Decide what should happen when the variable is missing: a clear failure message, or a skip? Then decide whether a skip is acceptable in CI. (Hint at the trade-off: a skipped integration test in CI is a gate that silently does nothing, the same class as the old `typecheck` placeholder.)
  Learn: 12-factor config; pytest-django / settings loading env (Phase 0 "split settings; secrets via env").

[MINOR] tests/integrations/ — integration tests not separated from unit tests
  `make test` now needs Docker. Think about pytest **markers** (e.g. `integration`) plus `--strict-markers` in `[tool.pytest.ini_options]` (still missing), so you can run fast unit tests alone and CI runs both. Also check whether `tests/integrations/` needs an `__init__.py` like `tests/` has. Look up pytest's "rootdir/importmode" and what happens when two test files in different folders have the same name.

[MINOR] tests/integrations/test_postgres.py:12-19 — the test name promises more than it asserts
  `result is not None` passes for any pgvector version, and `CREATE EXTENSION` permanently changes the dev DB. That's fine for Phase 0, but later the extension should come from a migration (Phase 4/7). Ask yourself which test then proves the migration does it.

[MINOR] docker-compose.yml:55-80 — MinIO health via a long-running curl sidecar
  It works (`--wait` waited for it), and it's a creative fix for an image without curl. Costs: a 4th container running forever with `restart: unless-stopped`, and `minio` itself shows no health status, so anything that later `depends_on: minio: condition: service_healthy` can't use it. Check whether the Chainguard MinIO image ships any binary that can do a health probe (e.g. `mc ready`), and compare the two in one line in your notes.

[MINOR] docker-compose.yml:47 + :26 — `chainguard/minio:latest` and `redis:8-alpine` are floating tags
  Redis went from a pinned patch version to a floating major. Chainguard's free tier mostly offers `latest`, which is a real constraint. Look up pinning by **digest** (`image@sha256:...`) as the alternative.

[MINOR] carried over — `marketdata/typecheck_probe.py` still present; no `[tool.pytest.ini_options]`; no `.gitattributes`; README empty (it now needs at least "copy .env.example to .env, change passwords, make up, make test", and the note that the DB runs on 5433).

[NIT] Makefile uses `docker-compose` (the old v1 command name). It works on your Docker Desktop (it resolves to v2.35), but CI runners and Linux installs may only have `docker compose`. `--wait` is v2-only anyway.
[NIT] .env.example contains `KITE_API_SECRET=replace-me`. Fine as a placeholder, but this file will grow, so keep "no real values here, ever" in mind. A secret-scanning pre-commit hook would enforce it.

### What's good (specific, max 3)
- All ports bound to `127.0.0.1`, and you moved Postgres to 5433 instead of fighting the native service. That's the right instinct, it just needs to reach the URL as well (see MAJOR).
- `make up` uses `--wait`, so the whole stack (including the MinIO sidecar) is healthy before the command returns. This is what makes `make up && make test` deterministic.
- `.env.example` is now a real contract: grouped, commented, placeholders only, and it already includes the encryption key the Phase 0 settings task needs.

### Acceptance criteria for this phase: NOT MET
- [~] Tooling: uv ✅ ruff ✅ mypy --strict ✅ · pytest config ❌ · pre-commit ❌
- [x] docker-compose: Postgres+pgvector ✅ Redis ✅ MinIO ✅ · `make up` ✅
- [ ] `make up && make test` green on a fresh shell (fails: DATABASE_URL)
- [ ] CI: lint → types → tests; OpenAPI artifact
- [ ] Split settings · secrets via env · encryption key
- [ ] Kite Personal app · compliance email + COMPLIANCE.md · ADR-001

### Interview question
"An integration test passes on your laptop and fails in CI, or worse, passes in both but against the wrong database. How do you design test configuration so that the environment a test runs in is explicit, verified by the test itself, and identical between local and CI?"
