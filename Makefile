.DEFAULT_GOAL := help
.PHONY: help up down api worker ui dev test lint

help: ## list the targets
	@grep -E '^[a-z]+: .*##' $(MAKEFILE_LIST) | awk -F': .*## ' '{printf "%-8s %s\n", $$1, $$2}'
up: ## start Qdrant, Postgres, Redis, Keycloak
	docker compose up -d
down: ## stop the services (data volumes are kept)
	docker compose down
api: ## run the API on 127.0.0.1:8011
	uv run uvicorn tekmiron.api.app:app --env-file .env --host 127.0.0.1 --port 8011 --reload
worker: ## run the ingestion worker
	uv run --env-file .env celery -A tekmiron.worker worker --pool=solo --loglevel=info
ui: ## run the UI dev server on 127.0.0.1:5173
	cd frontend && npm run dev
dev: ## run api, worker and ui together (Ctrl-C stops all)
	$(MAKE) -j3 -O api worker ui
test: ## run the tests
	uv run pytest
lint: ## check style, changes nothing
	uv run ruff check src tests scripts eval
