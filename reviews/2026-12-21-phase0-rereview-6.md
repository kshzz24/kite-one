## Review — Phase 0: port fix (re-review 6)
Verdict: CHANGES REQUESTED
Checks run:
- `make test` from a shell without DATABASE_URL → ❌ `1 failed, 1 passed`, `KeyError: 'DATABASE_URL'` (unchanged)
- Stack: postgres/redis healthy, minio up, sidecar healthy
- No other files changed since re-review 5 (only `.env.example:14`)

### Previous findings
- [MAJOR] DATABASE_URL port 5432 vs container 5433 → FIXED in `.env.example`. Also update your own `.env`: it was copied from the example earlier, and I can't read it to confirm.
- [MAJOR] nothing loads DATABASE_URL into pytest → STILL OPEN. This is now the only thing between you and `make up && make test` passing.
- [MINOR] test only asserts `is not None` / doesn't prove it hit the container; no markers / pytest config; probe file; `.gitattributes`; README; `docker-compose` v1 name; floating tags → still open.

### Findings
[MAJOR] tests/integrations/test_postgres.py:7 — `make test` fails on a fresh shell (carried over)
  Question: list every way an environment variable can reach the pytest process: the shell, the Makefile, a pytest plugin, Django settings reading a file, a CI `env:` block. Which of these also works in CI, where `.env` doesn't exist?
  Why it matters: this is the Phase 0 acceptance command. Right now it only passes if you happen to `export` the variable by hand, which is invisible, unrepeatable state.
  Prove it: open a new terminal, run `make up && make test`, and expect 2 passed. Then temporarily rename `.env` and expect a *clear* error message naming the missing variable, not a bare `KeyError` traceback.
  Learn: 12-factor config. This is where the "split settings; secrets via env" task starts. Consider doing it now: once Django settings own config loading, tests read from settings, not `os.environ`.

### What's good
- Quick, correct fix: the URL now matches the published port, so example values point at the container, not your native Windows Postgres.

### Acceptance criteria for this phase: NOT MET (unchanged from re-review 5, except the port)

### Interview question
"Where should configuration be loaded in a Django + Celery + pytest project: in the shell, in settings, or in each entry point? What goes wrong when each entry point loads it differently?"
