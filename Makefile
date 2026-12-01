.PHONY: up down migrate test lint format logs
up:
	docker compose up -d --build
down:
	docker compose down
migrate:
	docker compose run --rm migrate
test:
	cd backend && uv run --locked python -m pytest
	cd frontend && npm test
lint:
	cd backend && uv run --locked python -m ruff check . ../scripts && uv run --locked python -m ruff format --check . ../scripts && uv run --locked python -m mypy app
	cd frontend && npm run lint && npm run format:check && npm run build
format:
	cd backend && uv run --locked python -m ruff check --fix . ../scripts && uv run --locked python -m ruff format . ../scripts
	cd frontend && npm run format
logs:
	docker compose logs -f --tail=100
