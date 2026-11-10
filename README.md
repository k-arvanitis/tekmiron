## Run

Start the services (Qdrant, Postgres, Redis, Keycloak), then the API and the ingestion worker:

```bash
docker compose up -d
uv run uvicorn ai_learning_project.api.app:app --env-file .env --host 127.0.0.1 --port 8011
uv run --env-file .env python -m ai_learning_project.worker
```

Swagger UI: http://localhost:8011/docs. Keycloak setup: [docs/keycloak.md](docs/keycloak.md).
