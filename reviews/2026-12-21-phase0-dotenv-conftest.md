## Review — Phase 0: env loading via conftest (re-review 8)
Verdict: CHANGES REQUESTED
Checks run (fresh shell, no DATABASE_URL exported):
- `uv lock --check` ✅ (35 packages)
- `make test` → `1 passed, 1 deselected`; no make warnings
- `make integration` → ✅ `test_postgres_has_pgvector_extension PASSED`, the first time the DB test has passed from a clean shell
- `make check` → green (lint ✅, 22 formatted ✅, mypy strict ✅, unit tests ✅)
- Probe: `DATABASE_URL=<bogus port>` exported in the shell + `.env` present → test FAILED. So a real environment variable takes precedence over `.env` (python-dotenv's default `override=False`). That's the right precedence for CI.

### Previous findings
- [MAJOR] duplicate `test` target → FIXED.
- [MAJOR] `source .env` broken / shell-executes the file → FIXED (replaced by a dotenv parser in `tests/conftest.py`).
- [MINOR] `integration` missing from `.PHONY` → FIXED.
- [MAJOR] acceptance gate never touches the DB → STILL OPEN (below).
- [MINOR] `--strict-markers`, raw KeyError, `not None` assertion, probe file, `.gitattributes`, README, `docker-compose` v1, floating tags → still open.

### Findings
[MAJOR] Makefile:15,42 — `make test` and `make check` still exclude integration tests (carried over, narrowed)
  Question: you now have a working integration target. Which command is your "definition of green", the one you'd run before every commit and that CI will run? Does it include the only test that proves the infrastructure works?
  Why it matters: Phase 0 acceptance is `make up && make test`. Today that passes with Docker stopped. A fast unit-only target is valuable, but the *default* or *CI* gate has to include integration, or the DB path rots unnoticed. Bug class: a test layer that's excluded from every gate.
  Prove it: run `make down`, then your chosen gate command. It must go red. Run `make up` and the gate again → green.
  Learn: naming conventions people use (`test` = everything, `test-unit`/`unit` = fast) and how CI runs integration tests against service containers.

[MINOR] tests/conftest.py:7 — `.env` is loaded for every test, including unit tests
  Question: if a unit test accidentally reads `os.environ["REDIS_URL"]`, does it pass on your laptop? In CI?
  Why it matters: unit tests can quietly start depending on your local secrets file, so they pass locally and fail in CI with a confusing error. Consider loading env only where it's needed (an integration-scoped conftest, or a fixture), or making the dependency explicit. This becomes moot once Django settings own config loading.

[MINOR] pyproject.toml:11 — `python-dotenv` added as a runtime dependency, but only tests use it
  Question: in production (a container on a VPS), where do environment variables come from? Will anything read a `.env` file there? If yes, which layer reads it, and what wins when both exist?
  Decide this deliberately when you write the settings: either settings load `.env` for dev (then runtime is correct), or only tests/dev do (then it belongs in the dev group). Either is defensible; write down which.

[MINOR] tests/integrations/test_postgres.py:9,20 — a missing DATABASE_URL still produces a bare `KeyError`; the assertion only checks `not None` (carried over)
  In CI with no `.env` and a forgotten `env:` entry, the failure should say *what's missing*, not raise `KeyError` from deep inside `os`.

[MINOR] pyproject.toml [tool.pytest.ini_options] — no `--strict-markers` / `testpaths` (carried over)
  Now that `-m "not integration"` decides what runs, a misspelled marker silently moves an integration test into the unit run. `--strict-markers` turns that into an error.

[MINOR] carried over — `marketdata/typecheck_probe.py`; `.gitattributes`; empty README; `docker-compose` (v1 name) in Makefile; floating image tags; description text.

### What's good (specific, max 3)
- A real dotenv parser instead of shell `source`: no more shell-escaping or code-execution problems with secrets, and it works the same on Windows and Linux.
- Env precedence is correct: real environment variables override `.env` (verified with a bogus URL). That means CI can inject variables and a stray `.env` can't silently override them.
- `.env` is resolved from `Path(__file__)`, not the current directory, so pytest works no matter which folder it's started from.

### Acceptance criteria for this phase: NOT MET
- [~] Tooling: uv ✅ ruff ✅ mypy --strict ✅ pytest markers ✅ (strict-markers ❌) · **pre-commit config ❌**
- [x] docker-compose + `make up`
- [~] `make up && make test` green — green, but doesn't run the DB test; `make integration` does ✅
- [ ] **CI** (lint → types → tests; OpenAPI artifact)
- [ ] **Split settings · secrets via env · field-level encryption key**
- [ ] Kite Personal app · compliance email + COMPLIANCE.md · ADR-001

### Interview question
"Your app reads configuration from real environment variables, a `.env` file, and code defaults. Define the precedence order, explain why, and describe a bug that happens when two entry points (web, Celery worker, tests) load config with different precedence."
