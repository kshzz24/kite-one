## Review — Phase 0: Tooling + containers (re-review 3)
Verdict: CHANGES REQUESTED
Tests/lint/types (uv + make added to PATH for this run):
- `uv lock --check` → OK
- `make lint` → All checks passed (now with E, F, I, B, UP, S, DTZ, BLE)
- `make format-check` → 15 files already formatted
- `make typecheck` → `mypy --strict marketdata apps` → Success, 3 source files
- `make test` → 1 passed
- `docker compose config` → **FAILS**: `yaml: unmarshal errors: line 3: cannot unmarshal !!str "FROM py..."`
- `make up` → target doesn't exist

### Previous findings
- [MAJOR] mypy not strict → FIXED (`--strict` on the command line; the probe was typed to pass, which shows you checked the gate in both directions).
- [MINOR] ruff config → FIXED, with a well-chosen rule set and `S101` ignored only in tests.
- [MAJOR] Phase 0 infrastructure → still open (see below).
- [MINOR] pytest config, `.env.example`, `.gitattributes`, PATH/README → still open.

### Findings
[MAJOR] docker-compose.yml:1-31 — the file contains a Dockerfile, not a Compose file
  Question: what does a Dockerfile describe, and what does a Compose file describe? Which one does "Postgres + pgvector, Redis, MinIO" need?
  Why it matters: `docker compose config` rejects the file, so `make up` can't exist yet. The two are different tools: a Dockerfile *builds one image* (your app); a Compose file *runs several containers together* (Postgres, Redis, MinIO, and later your app) with networks, volumes and healthchecks. Phase 0 asks for the Compose file with the three backing services. A Dockerfile for the app is useful, but not needed yet. Bug class: mixing up two different tools (image build vs service orchestration).
  Prove it: `docker compose config` should print the resolved services. `docker compose up -d --wait` then `docker compose ps` should show postgres, redis and minio as healthy.
  Learn: Docker docs → "Dockerfile reference" vs "Compose file reference"; Python_Django_AI_Learning.md Part 2B (deployment).

[MAJOR → BLOCKER once used] (the Dockerfile content) — `COPY . .` with no `.dockerignore` copies `.env` and `.env.local` into the image
  Question: your `.gitignore` protects git. What protects a Docker image build from your secrets?
  Why it matters: Docker's build context ignores `.gitignore`. Every file in the folder, including `.env`, `.venv/` and `.git/`, gets copied into an image layer. Anyone who can pull the image can extract it with `docker history` / layer inspection, even if a later step deletes the file. Bug class: secret baked into a build artifact. It's not active yet because the file doesn't build, but it's a BLOCKER the moment it does.
  Prove it: after building, run `docker run --rm <image> ls -la /app` and expect NO `.env*` (except `.env.example`), no `.venv`, no `.git`.
  Learn: Docker docs → ".dockerignore" and "build context"; also look up multi-stage builds and why `.venv` from Windows can't run in a Linux image anyway.

[MINOR] Makefile:12 — `--strict` on `apps` goes beyond the spec, and there's no django-stubs plugin yet
  The spec says strict for marketdata/ai/ml/gateway, not apps. Strict on Django apps is possible but painful without the `mypy_django_plugin` (which needs settings). It's your call, but make it on purpose and write down the reason. Also remember to add `ai ml gateway` to this command as those packages appear, or the gate will silently skip them.

[MINOR] marketdata/typecheck_probe.py — leftover probe file
  It served its purpose. Delete it before your first commit so test scaffolding doesn't end up in the library.

[MINOR] carried over — no `[tool.pytest.ini_options]` (testpaths, `--strict-markers`); `.env.example` empty; no `.gitattributes`; README empty; uv/make not on PATH permanently.

[NIT] description still "Zerodha account helper".

### What's good (specific, max 3)
- The ruff rule set is chosen well: `S` (secrets), `DTZ` (naive datetimes) and `BLE` (blind except) match the exact bug classes in your checklist, and the `S101` ignore is scoped to tests only instead of disabled globally.
- The strict gate is now real, and you checked it with a probe: you made it fail, then made it pass.
- The Dockerfile content itself shows good instincts for later: dependency files copied before the source to make better use of the layer cache, `uv sync --frozen --no-install-project`, a pinned uv image tag (not `latest`). Keep it, but in a file named `Dockerfile`, with a `.dockerignore`.

### Acceptance criteria for this phase: NOT MET
- [~] Tooling: uv ✅ ruff ✅ mypy --strict ✅ pytest (unconfigured) · pre-commit ❌
- [ ] docker-compose: Postgres + pgvector, Redis, MinIO · `make up`
- [ ] CI
- [ ] Split settings · secrets via env · encryption key
- [ ] Kite Personal app · compliance email + COMPLIANCE.md · ADR-001

### Interview question
"You have a `.gitignore`, a `.dockerignore` and a secrets manager. For a single `.env` file containing a broker API secret, trace every place it could end up between your laptop and production: git, build context, image layers, CI logs, container env. Name the control that stops it at each step."
