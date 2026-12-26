# DevOps log — changes Claude made, for you to study later

You asked Claude to handle DevOps for now, so you can focus on development and come back to this later.
Every entry says **what** changed, **why**, and **what to study** when you backtrack.
Claude never commits: review each change with `git diff` and commit it yourself.

---

## 2026-12-25 — Phase 0 DevOps completion

### 1. `.gitattributes` (new)
- **What:** all text files are stored with LF line endings in the repo; `.bat`/`.ps1` keep CRLF; images/PDF/xlsx are binary.
- **Why:** you commit from Windows (CRLF), but CI and containers run Linux. A Makefile or shell script with CRLF fails there with errors that are hard to read (`/bin/sh^M: bad interpreter`). Before this file, normalisation depended on your machine's `core.autocrlf` setting, which other machines don't share.
- **Study:** `git help gitattributes` (the `text`, `eol`, `binary` attributes); `git ls-files --eol` to see what's stored vs. what's on disk.

### 2. `pyproject.toml` → `[tool.pytest.ini_options]`
- **What:** `testpaths = ["tests"]`, `addopts = ["--strict-markers"]`.
- **Why:** `make test` selects tests with `-m "not integration"`. Without strict markers, a typo like `@pytest.mark.intgration` is only a warning, and the test silently runs in the wrong group. `testpaths` stops pytest from searching `.venv/` and other folders for tests.
- **Study:** pytest docs: "Working with custom markers", "Configuration → addopts / testpaths".

### 3. `Makefile`
- **What:**
  - `docker-compose` → `$(COMPOSE)`, defaulting to `docker compose` (v2).
  - New `hooks` target (`make hooks` = install pre-commit, once per clone).
- **Why:** `docker-compose` (v1, with a hyphen) is the old standalone tool, and many Linux machines and CI runners no longer have it. **Quirk found on your machine:** `C:\msys64\usr\bin\make.exe` (MSYS2 make) passes only a few environment variables to recipes (HOME, PATH, SYSTEMROOT…). It drops `USERPROFILE`/`ProgramFiles`, so Docker can't find its compose plugin and `docker compose` fails *only inside make*. Workaround: `make up COMPOSE=docker-compose`. It also means `FOO=bar make target` doesn't pass FOO to recipes on this machine; `make target FOO=bar` does.
  - A better long-term fix is a Windows-native make or WSL2. Decide when you study this.
- **Study:** GNU make manual: "Variables from the environment", `?=` conditional assignment, command-line variable overrides; Docker Compose v1 → v2 migration.

### 4. `.pre-commit-config.yaml` (new) + hook installed in `.git/hooks/pre-commit`
- **What:** on every `git commit`, these checks run:
  - check-yaml, check-toml, check-merge-conflict
  - check-added-large-files (>500 KB)
  - detect-private-key
  - **gitleaks** (secret scanner)
  - ruff check
  - ruff format --check
  - mypy --strict
- **Design choices:**
  - **Check-only, no auto-fixers.** Hooks never rewrite your code; you run `make format` yourself. This keeps "I write every line" true.
  - **Ruff/mypy as `repo: local` hooks via `uv run`.** They use the exact versions in `uv.lock` and the config in `pyproject.toml`. The popular `mirrors-mypy` hook runs in an isolated environment without your dependencies or django-stubs, so its results would be wrong.
  - The mypy command is duplicated from `make typecheck`, because `make` isn't on your normal PATH. **Keep the two in sync** (when `ai/ ml/ gateway/` appear, add them to both).
- **Verified:** all 9 hooks pass on the repo; gitleaks found 2/2 fake secrets in a scratch folder.
- **Study:** pre-commit.com ("Creating new hooks", `language: system`, `pass_filenames`); how gitleaks rules work; why hooks are a convenience and CI is the real safety net (`git commit --no-verify` skips hooks).

### 5. `.github/workflows/ci.yml` (new)
- **What:** on push to main/master and on PRs, one job:
  1. checkout
  2. install uv
  3. `uv sync --locked`
  4. pre-commit (secrets + hygiene; ruff/mypy skipped here because the next steps run them)
  5. `make lint`
  6. `make format-check`
  7. `make typecheck`
  8. `make test`
  9. `make integration`
- **Key ideas:**
  - **Service container:** `pgvector/pgvector:pg17` (same image as compose), with a healthcheck so steps wait until Postgres is ready.
  - **No `.env` in CI.** `DATABASE_URL` comes from the job's `env:`. Your `conftest.py` calls `load_dotenv()`, which doesn't override real env vars, so CI's value wins. The CI password is a throwaway that exists only inside the job.
  - **`uv sync --locked`** fails if `uv.lock` doesn't match `pyproject.toml`, so CI never silently resolves different versions than your laptop.
  - **Same `make` targets as local**, so local and CI can't drift.
  - **Least privilege:** `permissions: contents: read`, a `timeout-minutes` limit, and `concurrency` cancels outdated runs.
  - Action versions are pinned and checked against GitHub tags: `actions/checkout@v7`, `astral-sh/setup-uv@v10.4.2` (no `v10` major tag exists, so it's pinned to the exact release).
- **Not verified yet:** the repo has no GitHub remote, so this workflow hasn't run. The YAML parses, and every step runs locally. The first push will be the real test.
- **Not done yet (needs DRF):** the OpenAPI schema artifact from Phase 0's CI task. It gets added once DRF + drf-spectacular exist.
- **Known gap (added 2026-12-26):** once settings require `DJANGO_SECRET_KEY`, CI's `env:` must provide a throwaway one, plus `DJANGO_SETTINGS_MODULE` for pytest-django. Claude adds these when pytest-django is pointed at `config.settings.test`.
- **Study:** GitHub Actions: "About service containers", "jobs.<id>.services", `concurrency`, `permissions`; pinning actions by tag vs. commit SHA (supply-chain security).

---

## 2026-12-26 — Ruff ignores for Django settings

- **What:** `pyproject.toml` → `[tool.ruff.lint.per-file-ignores]`:
  - `config/settings/*.py` ignores **F403** (`import *` used) and **F405** (name may come from a star import).
  - `config/settings/dev.py` additionally ignores **E402** (import not at top of file).
- **Why:** settings modules use `from .base import *` and then override names. That's the standard Django split-settings idiom, and the star import is the point. `dev.py` must call `load_dotenv()` *before* importing base, because base reads the environment at import time, so the late import is intentional.
- **Scope:** only those files. A star import anywhere else in the repo is still an error (checked with a probe file).
- **Study:** ruff docs → "Configuring Ruff → per-file-ignores". Ask yourself why a scoped ignore is better than removing a rule globally, or adding `# noqa` on every line.

---

## 2026-12-26 — CI throwaway secrets; pytest-django wiring (pending your test.py change)

- **What:** new CI step "Generate throwaway secrets for this run". It creates a random `DJANGO_SECRET_KEY` and a valid Fernet `ENCRYPTION_KEY`, masks both in the logs (`::add-mask::`), and exports them to later steps via `$GITHUB_ENV`.
- **Why:** your settings now fail closed without these. CI has no `.env`, and committing even a "test" key to the workflow trains bad habits and trips secret scanners. Fresh values per run mean nothing can leak that matters.
- **Experiment (worth remembering):** I set `DJANGO_SETTINGS_MODULE = "config.settings.test"` for pytest-django and ran `make test`. Result: `Missing required environment variable: DJANGO_SECRET_KEY`. **pytest-django imports settings before `tests/conftest.py` runs**, so loading `.env` in conftest is too late. I reverted the line to keep your gate green.
- **Done (same day, you asked Claude to do it and lifted the `config/`/`tests/` deny rules):**
  - `config/settings/test.py` now loads `.env` before `from .base import *` (same pattern as `dev.py`).
  - `pyproject.toml`: `DJANGO_SETTINGS_MODULE = "config.settings.test"` in `[tool.pytest.ini_options]`; E402 ignore extended to `config/settings/test.py`.
  - `tests/conftest.py`: `load_dotenv` removed (now just a comment). Env loading happens in one place per entry point: the settings module.
  - Verified: `make check` green; pytest prints `settings: config.settings.test (from ini)`; CI simulation (fake secrets + bogus `DATABASE_URL` in the real env) loads settings fine and fails only on the DB connection, which proves real env vars win over `.env`.
- **Deferred:** the django-stubs mypy plugin. It imports your settings during type checking, so mypy would also need these env vars (in pre-commit and CI). It gets added once pytest is wired.
- **Study:** GitHub Actions: "Workflow commands → add-mask", "Environment files → GITHUB_ENV"; pytest-django docs: "Configuring Django settings" (when settings are loaded relative to conftest files).

---

## Open items for you (outside Claude's allowed paths)
- ~~Delete `marketdata/typecheck_probe.py`~~: done (staged as deleted); commit it.
- `CLAUDE.md` hard rule 1 still lists "configs" as off-limits, and the "What you may do" section now allows config/DevOps changes. Consider rewording rule 1 so the two don't contradict.
- `make` and `uv` on your PATH permanently. Write the setup steps in `README.md` (or ask Claude to, since it's setup docs).
- Commit `reviews/devops-log.md`, so this log is in git and can't be lost.
