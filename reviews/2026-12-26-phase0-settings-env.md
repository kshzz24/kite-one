## Review — Phase 0: Split settings + env helper
Verdict: CHANGES REQUESTED
Tests/lint/types:
- `manage.py check` (dev, loads .env) → ✅ no issues
- Fail-closed probe: `DJANGO_SECRET_KEY=` (empty) with test settings → ✅ `ValueError: Missing required environment variable: DJANGO_SECRET_KEY`
- Hard-coded `django-insecure` key in config/ → ✅ gone (count 0 in every file)
- `make check` → ❌ stops at lint: 6 ruff errors (5× F403/F405/E402 in settings modules, 1× E501 in base.py:93)
- Password hashing under test settings → ❌ `ValueError: Couldn't load 'Argon2PasswordHasher' algorithm library: No module named 'argon2'`
- `ALLOWED_HOSTS` under dev settings → empty (diffsettings shows no override)
- No tests for `config/env.py` found

### Findings
[MAJOR] config/settings/test.py:3 — Argon2 is configured as the test hasher: it's deliberately slow, and it isn't installed
  Question: what was the goal of overriding `PASSWORD_HASHERS` in test settings, and does Argon2 move you toward that goal or away from it?
  Why it matters: Argon2 is a *stronger* production hasher, designed to be slow and memory-hard. It's the opposite of what tests need. It also needs the `argon2-cffi` package, which isn't installed, so the **first test that creates a user or sets a password crashes** with the error above. Nothing fails today only because no test hashes a password yet. In Phase 2 (auth) every auth test would fail. Bug class: a misconfiguration that only fails when the feature is first used (latent failure).
  Prove it: a unit test under test settings that calls `make_password("x")`, checks that the result starts with the prefix of the hasher you intended, and passes in well under a second.
  Learn: Django docs → "Password management in Django" (hasher list, identifiers like `md5$…`), "Writing and running tests → speeding up the tests".

[MAJOR] config/settings/base.py:32 vs .env.example — settings read `ALLOWED_HOSTS`, but `.env.example` defines `DJANGO_ALLOWED_HOSTS`
  Question: you have one variable name in the settings and another in the example file. Which one does your `.env` contain, and what value does Django end up with?
  Why it matters: the result is a silently empty list (confirmed with diffsettings). In dev, `DEBUG=True` hides this: Django still allows `localhost`/`127.0.0.1` when the list is empty. In prod, every request would get a 400 Bad Request. **This is the second time** config has drifted between two files: the first was the DB port (5432 in the URL vs 5433 in compose). Bug class: duplicated configuration with no single source of truth.
  Prove it: a test that collects every variable name settings read through your helpers and asserts each one appears in `.env.example`. Or simpler: a test that loads settings with `.env.example` values and checks that `ALLOWED_HOSTS` is not empty.
  Learn: "single source of truth"; 12-factor config. Think about whether the helpers should *require* env vars that prod needs, instead of defaulting to empty.

[MAJOR] config/env.py — no tests
  Question: `env.py` is pure functions with edge cases you already thought about (empty string, `"false"`, trailing commas). What stops a later refactor from breaking `get_bool_env("x")` for `"FALSE"`?
  Why it matters: these functions decide whether production runs with DEBUG on and which hosts are trusted. They're the cheapest code in the repo to test and among the most expensive to get wrong. Phase 0 asks for tests on everything that runs.
  Prove it (unit tests, use `monkeypatch.setenv/delenv`):
    1. required: missing → error naming the variable; `""` → error; `"  "` → decide what should happen, then test it (see MINOR below)
    2. bool: `TRUE`/`1`/`yes` → True; `false`/`0`/`No` → False; `banana` → ValueError; unset → the default
    3. list: `"a, b,"` → `["a", "b"]`; unset with default → a *copy* (mutating the result doesn't change the default)
  Learn: pytest docs → "monkeypatch"; why env state must not leak between tests.

[MINOR] make check is red — lint
  - F403/F405 (`import *`) and E402 (import after `load_dotenv`) in `config/settings/`: these are the accepted settings idiom, and in `dev.py` the import order is *deliberate*. I can add a ruff ignore scoped to `config/settings/*.py` if you ask (it's a tool-config change).
  - E501 at `base.py:93` (the generated password-validator line) is yours to wrap.

[MINOR] config/env.py:5-7 — `get_required_env` accepts whitespace-only values, and raises `ValueError`
  `DJANGO_SECRET_KEY="   "` passes the check. Decide whether that should count as "missing". Also look up `django.core.exceptions.ImproperlyConfigured`: it's the exception Django itself raises for bad settings, and tools and readers recognise it. Either is defensible; choose deliberately.
  Keep doing what you do now: the error names the *variable*, never the *value*. For secrets, that's exactly right.

[MINOR] config/settings/dev.py:5 — `BASE_DIR` computed a second time
  You need the path before importing base, so the duplication has a reason. But there are now two places to keep in sync. Is there a way to find `.env` that doesn't depend on counting `.parent` calls twice?

[NIT] dev.py / test.py — `INSTALLED_APPS = [*INSTALLED_APPS]` overrides with no change; delete them until you actually add an app.

### What's good (specific, max 3)
- Fail closed works and the message is right: a missing secret stops startup with the variable's *name*, and the value is never echoed. Verified.
- `load_dotenv()` runs **before** `from .base import *` in dev.py. You understood that base reads the environment at import time, so the order matters, and `load_dotenv`'s default (no override) keeps real env vars (CI) winning.
- `get_bool_env` is strict: unknown values raise instead of falling back to a default, and `get_list_env` returns a *copy* of the default, which avoids the shared mutable default bug.

### Acceptance criteria for this phase: NOT MET
- [x] Split settings (base/dev/test); fail-closed entry points (wsgi/asgi)
- [~] Secrets via env — SECRET_KEY ✅; ALLOWED_HOSTS name mismatch ❌; DATABASE_URL not wired into DATABASES yet
- [ ] Field-level encryption key (load + validate)
- [ ] `make check` green (lint red)
- [ ] pytest-django using `config.settings.test` (Claude's part, once you're ready)
- [ ] CI green on first push · Kite Personal app · compliance email + COMPLIANCE.md · ADR-001

### Interview question
"Your settings read twenty environment variables. How do you make sure that a typo in a variable name, a variable that's missing in one environment, or an invalid value is caught at deploy time and not by the first user request? What would you validate at startup, and how would you test it?"

### Update (same day)
- `config/env.py` tests: **deferred by the user**. Revisit before `/phase-gate 0`.
