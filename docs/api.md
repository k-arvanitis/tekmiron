# API

Base `http://localhost:8011`. Every route except `/health` needs a Keycloak bearer token. Swagger UI is at `/docs`.

| Route | Who | Notes |
|---|---|---|
| `GET /health` | anyone | `{"status":"ok"}` |
| `GET /me` | user | user id, groups, roles |
| `POST /v1/chat/stream` | user | Server-sent events: `status`, `token` (draft), `reset`, `final` (verified answer, sources, metrics, searches), `error` |
| `POST /v1/chat` | user | Non-streaming; 502 when the answer fails validation |
| `GET /v1/conversations` | user | Own chats, newest first |
| `GET /v1/conversations/{id}/messages` | user | Turns with sources and technical details |
| `DELETE /v1/conversations/{id}` | user | Also deletes the agent's memory of it |
| `GET /v1/documents` | user | Documents the caller's groups can read |
| `GET /v1/documents/{id}/file` | user | Original file or PDF preview, group-checked |
| `GET /v1/documents/{id}/parsed` | user | What ingestion made of each page |
| `GET /v1/documents/{id}/sheets` | user | Raw vs cleaned rows of a sheet |
| `POST /v1/documents` | admin | Upload with the groups that may read it; 202 and a background job |
| `DELETE /v1/documents/{id}` | admin | Removes vectors, files and the row; audit-logged |
| `GET /v1/admin/{overview,failures,slowest,flagged}` | admin | Turn metrics only, no question or answer text |
| `GET /v1/admin/trace/{id}` | admin | LangSmith link for one turn |
