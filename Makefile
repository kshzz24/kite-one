.PHONY: lint format format-check typecheck test integration check up down ps logs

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
	docker-compose up -d --wait

down:
	docker-compose down

ps:
	docker-compose ps

logs:
	docker-compose logs -f

check: lint format-check typecheck test
