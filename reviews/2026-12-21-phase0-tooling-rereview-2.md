## Review — Phase 0: Tooling (re-review 2)
Verdict: CHANGES REQUESTED
Tests/lint/types (run with uv and make added to PATH for this run):
- `uv lock --check` → OK
- `make check` → exit 0: ruff check passed, 12 files formatted, `mypy marketdata` "Success: no issues found in 1 source file", pytest 1 passed
- `make up` → target doesn't exist

### Previous findings
- [MAJOR] django-stubs 1.9.0 → FIXED. The lock now has django-stubs 6.1.3, django-stubs-ext 6.1.3 and mypy 2.4.1, and the venv matches.
- [MAJOR] typecheck placeholder → PARTLY FIXED. mypy now runs and `check` includes it, but it isn't strict (see below).
- [MAJOR] Phase 0 infrastructure → still open.
- [MINOR] ruff/pytest config, empty .env.example, CRLF/.gitattributes, PATH → still open.

### Findings
[MAJOR] Makefile:12 + pyproject.toml [tool.mypy] — the type gate runs, but not in strict mode
  Question: the spec says `mypy --strict` on marketdata/ai/ml/gateway. Write `def add(a, b): return a + b` in `marketdata/` and run `make typecheck`. Does it fail?
  Why it matters: I tested this with a scratch file under your project config, and mypy reported "Success: no issues found". With `--strict` it reported "Function is missing a type annotation". Your gate accepts untyped code in exactly the packages where the spec requires full typing. Bug class: a gate that is configured more weakly than the requirement.
  Prove it: add an untyped function to a scratch module in `marketdata/`. `make typecheck` must exit non-zero. Remove the function, and it must pass again.
  Learn: mypy config docs → "strict" (global only) vs the per-module flags it enables (`disallow_untyped_defs`, etc.). Decide between: (a) `--strict` on the command line for the 4 packages, or (b) per-module overrides listing the flags. Think about which one pre-commit and CI can share without drift.

[MAJOR] repo — Phase 0 infrastructure still missing (carried over)
  Missing: docker-compose (Postgres + pgvector, Redis, MinIO), `make up`, `.pre-commit-config.yaml`, CI workflow, split settings + encryption key. The smoke test still only checks `1 + 1 == 2`.
  Question (same as before): which part of `make up && make test` can run today?

[MINOR] pyproject.toml — still no `[tool.ruff]` / `[tool.pytest.ini_options]`
  Ruff's defaults don't catch the bug classes your checklist cares about (`S`, `DTZ`, `BLE`). Without `--strict-markers`, a typo in a marker such as `@pytest.mark.intergration` is silently accepted.

[MINOR] .env.example — still empty. [MINOR] No `.gitattributes`; `.gitignore` is CRLF. [MINOR] uv and make still need a permanent PATH entry plus README setup steps.

[NIT] pyproject.toml — `mypy>=1.16,<2.5` is a reasonable explicit cap, but write down *why* it's capped (django-stubs compatibility) in a comment or ADR note. Otherwise, six months from now you won't know whether removing it is safe.
[NIT] description still "Zerodha account helper".

### What's good (specific, max 3)
- The stubs fix is correct and verified. You set a meaningful lower bound (`>=6.1.3,<7`) that matches the Django major instead of an ancient floor. The resolver can't silently fall back to old versions again.
- `typecheck` now runs a real tool, and `check` includes it, so `make check` is one command that covers all gates.
- `marketdata/__init__.py` exists, so the gate has a target from day one.

### Acceptance criteria for this phase: NOT MET
- [~] Tooling: uv ✅, ruff runs (unconfigured), mypy runs (not strict), pytest runs (unconfigured), pre-commit ❌
- [ ] docker-compose + `make up`
- [ ] CI
- [ ] Split settings, secrets via env, encryption key
- [ ] Kite Personal app · compliance email + COMPLIANCE.md · ADR-001

### Interview question
"A CI gate passes, but you later find it was checking less than the policy said it should. How do you design quality gates so that a gate that's too weak fails loudly instead of silently? Think about testing the gate itself."
