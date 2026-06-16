.PHONY: up down logs ps backend-shell db-shell test fmt lint typecheck clean

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=200

ps:
	docker compose ps

backend-shell:
	docker compose exec backend bash

db-shell:
	docker compose exec db psql -U $${POSTGRES_USER:-investtracker} -d $${POSTGRES_DB:-investtracker}

test:
	docker compose run --rm backend pytest

migrate:
	docker compose run --rm backend alembic upgrade head

migration:
	@read -p "Migration message: " msg; \
	docker compose run --rm backend alembic revision --autogenerate -m "$$msg"

lint:
	docker compose run --rm backend ruff check .
	docker compose run --rm frontend npm run lint

typecheck:
	docker compose run --rm backend mypy app
	docker compose run --rm frontend npm run typecheck

clean:
	docker compose down -v
	rm -rf backend/.venv backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache
	rm -rf frontend/node_modules frontend/.next
