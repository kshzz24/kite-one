.PHONY: lint format format-check typecheck test integration check up down ps logs hooks

# Compose v2 is "docker compose". On this Windows machine, MSYS2 make passes
# only a few env vars to recipes, so Docker can't find its compose plugin.
# Override per run:  make up COMPOSE=docker-compose
COMPOSE ?= docker compose

lint:
	uv run ruff check .

format:
	uv run ruff format .

format-check:
	uv run ruff format --check .

typecheck:
	uv run mypy --strict marketdata apps

test:
	uv run pytest -m "not integration"

integration:
	uv run pytest -m integration -v

up:
	$(COMPOSE) up -d --wait

down:
	$(COMPOSE) down

ps:
	$(COMPOSE) ps

logs:
	$(COMPOSE) logs -f

check: lint format-check typecheck test integration

# One-time per clone: install the git pre-commit hooks.
hooks:
	uv run pre-commit install
