# Configuration

Copy `.env.example`; every key is listed there with a default or a fake value. The required ones:

| Variable | Description |
|---|---|
| `OPENROUTER_API_KEY` | All LLM and VLM calls |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL` | Postgres credentials; the URL must use the same ones |
| `KEYCLOAK_ADMIN_PASSWORD` | Keycloak bootstrap admin; Compose refuses to start without it |
| `APP_UID` | uid that owns `./data` inside the containers (`id -u`) |

Optional: `LANGSMITH_*` for traces, `AGENT_MODEL`, `AGENT_REASONING_EFFORT`, `SUFFICIENCY_ENABLED`, `FAITHFULNESS_ENABLED`, `HF_TOKEN`.
