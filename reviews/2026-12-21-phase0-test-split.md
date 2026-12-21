## Review — Phase 0: test markers + integration target (re-review 7)
Verdict: CHANGES REQUESTED
Checks run (fresh shell, no DATABASE_URL exported):
- `make test` → `1 passed, 1 deselected`, plus make warnings: `Makefile:31: warning: overriding recipe for target 'test'` / `Makefile:16: ignoring old recipe`
- `make integration` → ❌ `/bin/sh: line 1: source: .env: file not found` (`.env` exists in the repo root)
- `make check` → green (lint ✅, 20 files formatted ✅, mypy strict ✅, tests `1 passed, 1 deselected`)
- `uv lock --check` ✅

### Previous findings
- [MAJOR] pytest never receives DATABASE_URL → NOT FIXED. The integration path now has a loader, but it doesn't work (see below), and the default path skips the test entirely.
- [MINOR] markers / pytest config → PARTLY FIXED: markers registered, `--strict-markers` still missing.

### Findings
[MAJOR] Makefile:16 + :31 — `test` defined twice; the default suite now never touches the database, and `check` inherits that
  Question: Phase 0 acceptance is `make up && make test`. After this change, which part of that command proves Postgres + pgvector work?
  Why it matters: none of it does. The second `test` recipe silently replaces the first (make only warns), and it deselects the only test that touches infrastructure. `make check` is green while the DB path is untested. It's the same class as the old `typecheck` placeholder: a gate that passes without checking what it claims to. Splitting unit and integration tests is a good idea; the problem is that nothing in your gates runs the integration half.
  Prove it: break the DB on purpose (e.g. `make down`, or a wrong port in the env) and run the command you consider "the" acceptance gate. It must go red. Today `make check` stays green.
  Learn: GNU make manual → "Multiple rules for one target" (why it's a warning, not an error); test pyramid / which gate runs which layer locally vs in CI.

[MAJOR] Makefile:34 — `source .env` fails: "file not found", even though the file exists
  Question: when the shell runs `source NAME` and NAME contains no `/`, where does it look for the file? Is that the same in bash's normal mode, bash's POSIX mode, and `dash` (the `/bin/sh` on most Linux CI runners, which has no `source` at all)?
  Why it matters: the target works nowhere. It fails here on Windows/MSYS, and on Ubuntu CI it would fail differently. Two more things about the approach itself:
    1. `set -a; source .env` *executes* the file as shell code. A password containing `$`, a backtick, a space or `#` is changed or broken without warning, and any shell syntax in the file runs.
    2. In CI there is no `.env`, so this target can't be your CI path anyway. Then who provides the variables there?
  Bug class: implicit shell dependency, plus treating a data file as code.
  Prove it: `make integration` from a fresh terminal → `1 passed`. Then a variant: a password containing `$` in a scratch env file must reach the test unchanged.
  Learn: `make` uses `/bin/sh` unless `SHELL` is set; POSIX `.` vs bash `source`; why dotenv parsers exist (and the Phase 0 "settings via env" task, which removes the need for shell loading).

[MINOR] Makefile:1 — `integration` missing from `.PHONY`
  If a file or folder named `integration` ever appears in the root, `make integration` will report "up to date" and run nothing. (You have a `tests/integrations/` folder, so the name is close already.)

[MINOR] pyproject.toml [tool.pytest.ini_options] — markers registered, but no `--strict-markers` (`addopts`) and no `testpaths`
  Without strict markers, `@pytest.mark.intgration` is only a warning, and that test silently joins the *unit* run because `-m "not integration"` doesn't match it. Prove it: a scratch test with a misspelled marker should make pytest exit non-zero.

[MINOR] tests/integrations/test_postgres.py:9 — still a raw `os.environ[...]` (KeyError when the variable is missing) and a `not None` assertion (carried over). Also `unit` and `slow` markers are registered but nothing uses them. Either use them or remove them until you need them.

[MINOR] carried over — `marketdata/typecheck_probe.py`; `.gitattributes`; empty README; `docker-compose` v1 name in the Makefile; floating image tags; description text.

### What's good (specific, max 3)
- The unit/integration split with registered markers is the right structure: a fast suite that needs no Docker, and a separate suite that does. It just needs to be wired into a gate.
- The test now has a return type annotation (`-> None`). It isn't required by mypy for `tests/`, but it's a good habit.
- You chose to load env in *one* place (the Makefile target) instead of sprinkling `load_dotenv()` in tests. The idea of a single loading point is right; the place and mechanism need rethinking.

### Acceptance criteria for this phase: NOT MET
- [~] Tooling: uv ✅ ruff ✅ mypy --strict ✅ pytest markers ✅ (strict-markers ❌) · pre-commit ❌
- [x] docker-compose + `make up`
- [ ] `make up && make test` green **and actually exercising Postgres/pgvector**
- [ ] CI · split settings + encryption key · Kite app · compliance email · ADR-001

### Interview question
"You split tests into fast unit tests and slow integration tests. Six months later, a production outage is traced to a bug the integration suite would have caught, but it hadn't run in weeks. How do you structure local gates, pre-commit, CI on PRs and CI on main so that every test layer runs where it should, and someone notices when one is skipped?"
