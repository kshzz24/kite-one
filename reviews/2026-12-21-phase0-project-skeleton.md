## Review — Phase 0: Project skeleton (uv app layout)
Verdict: BLOCKED
Tests/lint/types: no Makefile, so make test/lint/typecheck don't exist. Run directly from .venv: ruff check → "All checks passed!" (nothing to lint yet). pytest → "no tests ran" (exit code 5, which CI treats as a failure). mypy not run: no config and no packages yet. `uv` isn't on PATH in Git Bash, so `uv lock --check` couldn't run.

State reviewed: untracked working tree (no commits yet) — pyproject.toml, .gitignore, uv.lock, .python-version.

### Findings
[BLOCKER] .gitignore:1 — `.env/` still matches directories only; a `.env` file is not ignored
  Question: `git check-ignore -v .env` prints nothing for this repo. What does that tell you, and what does the trailing `/` change?
  Why it matters: the first `git add .` after you put the Kite API secret in `.env` commits it, and history keeps it even after you delete the file. Bug class: secret leak via an ignore pattern that matches the wrong kind of path (file vs directory).
  Prove it: create an empty `.env` and an `.env.local`, run `git check-ignore -v` on both, and expect a matching rule for each. Then make sure `.env.example` is NOT matched, because you want to commit that one.
  Learn: `git help gitignore` → PATTERN FORMAT (trailing slash, leading slash, `!` negation).

[MAJOR] .gitignore:2 — the file ignores itself, so the ignore rules never reach the repo
  Question: `git status` doesn't list `.gitignore` as untracked. Why? And what protects a fresh clone, or CI, from committing `.env`?
  Why it matters: protection that exists only on one machine. Every other clone, and the CI runner, starts with no ignore rules. Bug class: config that isn't version-controlled.
  Prove it: `git check-ignore -v .gitignore` currently prints `.gitignore:2`. After the fix it should print nothing, and `git status` should list `.gitignore` as untracked.
  Learn: which files belong in version control (anything that makes the repo behave the same on every machine).

[MAJOR] pyproject.toml — Phase 0 CORE tooling config is missing
  Question: if CI ran today, which command would prove the code is linted, typed and tested?
  Why it matters: no `[tool.ruff]`, `[tool.mypy]` (with strict mode for marketdata/ai/ml/gateway) or `[tool.pytest.ini_options]`. Without them, every tool runs on defaults, and those defaults will differ between your editor, pre-commit and CI. Bug class: tool configuration that varies by environment.
  Prove it: with the config in place, a deliberately untyped `def f(x): return x` in `marketdata/` fails `make typecheck`. The same function in `apps/` passes, if you chose a lighter mode there.
  Learn: the mypy docs on per-module options (and why `strict` can't be set per module); the ruff rules page.

[MAJOR] repo root — no Makefile, docker-compose.yml, .pre-commit-config.yaml, .env.example, tests/ or CI workflow
  Question: what's the smallest set of files that makes `make up && make test` pass on a fresh clone?
  Why it matters: the Phase 0 acceptance criterion is a running, tested skeleton. Right now it's dependencies only. Bug class: none yet; this is an incomplete phase.
  Prove it: a smoke test that connects to the compose Postgres and runs `CREATE EXTENSION IF NOT EXISTS vector`. That proves the DB, the extension and the test wiring in one go.
  Learn: Python_Django_AI_Learning.md §1.8 (testing, tooling).

[MINOR] tooling — `uv` and `make` aren't on PATH in Git Bash
  `uv` works only where you installed it, so check `where uv` in PowerShell and add that folder to Git Bash's PATH. For make: `make.exe` already exists at `C:\msys64\usr\bin\make.exe` (MSYS2), and `mingw32-make.exe` is in `C:\MinGW\bin`. You could put the MSYS2 one on PATH instead of installing another. Decide, and write it in the README "setup" section.

[MINOR] PROJECt.md — the filename casing differs from what CLAUDE.md and the docs refer to (`project.md`)
  It works on Windows (case-insensitive) but breaks on a Linux CI runner or any tool that resolves the path. Rename it with `git mv` once it's tracked.

[NIT] pyproject.toml:4 — `description = "Zerodha account helper"` is left over from the old name; match the spec's pitch.
[NIT] README.md — empty. Even two lines of setup (`uv sync`, `make up`, `make test`) make your fresh-clone test meaningful.

### What's good (specific, max 3)
- Switched to app layout properly: no `[build-system]`, the lockfile shows `source = { virtual = "." }`, `src/` is gone, and the venv has no stale `zerodha` install. Clean change, no leftovers.
- Dev dependencies are separated into `[dependency-groups] dev`, and `uv.lock` exists. Commit it.
- `.python-version` pins 3.12, and Django 6.1.4 resolved against it, so the version question is settled by the lock.

### Acceptance criteria for this phase: NOT MET
- [ ] `make up && make test` green locally — no Makefile, compose file or tests
- [ ] Green in CI — no workflow
- [ ] uv/ruff/mypy --strict/pytest/pre-commit configured — dependencies installed, config missing
- [ ] docker-compose: Postgres + pgvector, Redis, MinIO
- [ ] Split settings; secrets via env; field-level encryption key
- [ ] Kite Personal app created
- [ ] Compliance email sent and logged in COMPLIANCE.md
- [ ] ADR-001 (Stage A price source) accepted

### Interview question
"Your service's secrets live in a `.env` file during development. Walk me through every way that secret could leak: git, Docker images, logs, CI, crash reports. For each one, what control stops it, and which of those controls run on every developer's machine instead of only yours?"
