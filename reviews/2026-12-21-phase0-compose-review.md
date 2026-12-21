## Review — Phase 0: Docker Compose + Dockerfile (re-review 4)
Verdict: CHANGES REQUESTED
Tests/lint/types: unchanged since last review (lint/format/typecheck/test all green in the previous run; no Python changes since).
Compose:
- `docker compose config` with your current `.env` → fails fast: `required variable POSTGRES_PASSWORD is missing a value` (good behaviour, see below).
- With dummy values → resolves. All published ports have **no host_ip** (bound to all interfaces).
- Image tags (`docker manifest inspect`): `pgvector/pgvector:pg17` EXISTS · `redis:8.12.2-alpine` EXISTS · `quay.io/minio/minio:RELEASE.2025-09-07T16-13-09Z` NOT RESOLVED. Neither `minio/minio:latest` nor `quay.io/minio/minio:latest` resolved either, so this may be a registry or distribution change, not just a typo.
- `make up` → target still doesn't exist.

### Previous findings
- [MAJOR] Dockerfile inside docker-compose.yml → FIXED: split into `Dockerfile` + a real Compose file.
- [MAJOR→BLOCKER] `COPY . .` without `.dockerignore` → FIXED: `.dockerignore` excludes `.env`, `.env.*` (keeps `.env.example`), `.venv`, `.git` and caches.
- [MINOR] probe file, pytest config, `.env.example`, `.gitattributes`, README, PATH → still open.

### Findings
[MAJOR] docker-compose.yml:11,30,58-59 — Postgres, Redis and MinIO ports published on all network interfaces
  Question: when you're on café or office Wi-Fi, who else on that network can reach `<your-laptop-ip>:5432`?
  Why it matters: `"5432:5432"` means `0.0.0.0:5432` (confirmed in the resolved config: no host_ip). Your database, cache and object store become reachable from the local network, protected only by a password. Bug class: unnecessary network exposure (attack surface). The same mistake on a VPS is how databases end up exposed to the whole internet.
  Prove it: after `make up`, run `docker compose ps`. The PORTS column should show `127.0.0.1:5432->5432/tcp`, not `0.0.0.0:...`.
  Learn: Compose file reference → `ports` short syntax with a host IP.

[MAJOR] docker-compose.yml:47 — MinIO image tag doesn't resolve
  Question: what happens on a fresh clone (or in CI) when `docker compose up` can't pull an image?
  Why it matters: `make up` will fail before any test runs. I couldn't resolve this tag, or `latest`, from either quay.io or Docker Hub. I believe MinIO changed how it distributes the community edition in 2025, but I'm not sure of the current state, so don't rely on my memory. Verify with `docker pull <image>` and check MinIO's GitHub/README for where images are published now. If MinIO no longer publishes usable images, choosing another S3-compatible server is a real decision and belongs in an ADR (cost, licence, S3 API compatibility, image availability).
  Prove it: `docker compose pull` succeeds for all three services on a clean machine.

[MAJOR] Makefile — still no `up` / `down` targets (carried over; Phase 0 acceptance is literally `make up && make test`)
  Question: `docker compose up -d` returns as soon as containers *start*. How does `make up` make sure Postgres is *accepting connections* before `make test` runs?
  Hint at the concept: your healthchecks are already defined. Look up the flag that makes `up` wait for them.

[MINOR] docker-compose.yml:70 — MinIO healthcheck relies on `curl` inside the image
  Many minimal images don't ship curl, and if it's missing the container is "unhealthy" forever. Check this: once you have a working image, run `docker compose exec minio sh -c "command -v curl"`. If curl is absent, look for the health command MinIO documents for its own images.

[MINOR] docker-compose.yml:29-33,39 — Redis password passed as a command-line argument
  Command arguments are visible in `docker inspect` and process listings (`ps` inside the container), and `redis-cli -a` prints a warning about exactly this. For local dev that's acceptable, but know the trade-off and look up how Redis reads config from a file or env (`REDISCLI_AUTH` for the CLI side). Write down whichever you choose.

[MINOR] .env.example — still empty, and the Compose file now *requires* POSTGRES_PASSWORD, REDIS_PASSWORD, MINIO_ROOT_PASSWORD
  A fresh clone fails on the first missing variable, one at a time. The example file is the contract: list every variable the stack needs, with placeholder values. Your `:?` messages are good, but they're the safety net, not the documentation.

[MINOR] marketdata/typecheck_probe.py — still present; delete before the first commit.

[NIT] `container_name:` on every service stops you running a second copy of the stack (e.g. a separate test stack or a second checkout). Do you need fixed names?
[NIT] `pgvector/pgvector:pg17` pins the Postgres major but not the pgvector version. Fine for now; know that `docker pull` can change pgvector underneath you.
[NIT] Dockerfile runs as root and `CMD` points at a `manage.py` that doesn't exist yet. Fine to leave until the app container is actually used.

### What's good (specific, max 3)
- `${VAR:?message}` for every password: the stack refuses to start without secrets instead of falling back to a default password. Verified, it failed fast with a clear message. This is the "fail closed" pattern.
- Real healthchecks on all three services (`pg_isready` with `$$` escaping so the *container's* env is used, Redis `PING`), with `start_period`. That's what makes a reliable "wait until ready" possible.
- `.dockerignore` mirrors your `.gitignore` secrets section, including the `!.env.example` negation. Both git and Docker are now protected.

### Acceptance criteria for this phase: NOT MET
- [~] Tooling: uv ✅ ruff ✅ mypy --strict ✅ · pytest config ❌ · pre-commit ❌
- [~] docker-compose: Postgres+pgvector ✅ Redis ✅ MinIO ❌ (image) · `make up` ❌
- [ ] `make up && make test` green (incl. a test that touches Postgres/pgvector)
- [ ] CI
- [ ] Split settings · secrets via env · encryption key
- [ ] Kite Personal app · compliance email + COMPLIANCE.md · ADR-001

### Interview question
"Your docker-compose stack has healthchecks, but in CI the tests still sometimes fail with 'connection refused' on the first query. Walk me through the possible causes: container started vs ready, healthcheck checking the wrong thing, DNS/network, test runner starting too early. How would you make startup deterministic?"
