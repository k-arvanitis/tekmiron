# Keycloak: local development setup

Keycloak runs as a separate Compose service. The API validates Keycloak access
tokens; the old shared API keys are no longer accepted.

## Configure credentials

Add these entries to the existing, git-ignored `.env` file, replacing the password:

```dotenv
KEYCLOAK_ADMIN_USERNAME=admin
KEYCLOAK_ADMIN_PASSWORD='replace-with-a-strong-unique-password'
```

Compose requires the password to be set, including when running commands for
other services. Never commit the real password. Bootstrap credentials create the
initial administrator; changing these variables later does not reset its password.

## Start only Keycloak

Before startup on the shared server, check current load and available memory.
The container is limited to one CPU, 1 GiB RAM, no container swap, 256 tasks,
and a 512 MiB Java heap. Preserve at least 10 GiB host MemAvailable as the headroom
target. Start one instance and monitor a five-minute startup smoke test before
leaving it running. If it fails under these limits, inspect the failure before
agreeing a revised budget.

```bash
free -h
uptime
docker compose config --quiet
docker compose up -d --no-deps keycloak
docker compose logs --tail=100 keycloak
docker stats --no-stream ai-learning-keycloak
```

During the smoke test, monitor host MemAvailable, swapping and memory pressure
(`free -h`, `vmstat 1`, and `/proc/pressure/memory`) alongside container usage.
Record elapsed startup time, peak container memory (`memory.peak` in the container's
cgroup), and container exit status. Stop only this service if host headroom falls
toward 10 GiB, swapping or pressure appears, or other workloads degrade:

```bash
docker compose stop keycloak
```

Open <http://localhost:8086/admin/> and sign in using the configured credentials.
If Docker runs on a remote server, forward local port 8086 to port 8086 on that
server using your SSH client or IDE, then open the same URL locally.

The port binds only to the server's loopback interface. Users, realms, and settings
persist in the `ai_learning_keycloak_data` volume when the container is recreated.
Deleting that volume deletes this identity data.

## Connect Swagger and FastAPI

In realm `ai-learning`, configure the public OpenID Connect client `rag-swagger`:

- Client authentication off, Standard flow on, Require PKCE on with S256.
- Direct access grants and implicit flow off.
- Valid redirect URI: `http://localhost:8011/docs/oauth2-redirect`.
- Web origin: `http://localhost:8011`.
- In `rag-swagger-dedicated`, add a Group Membership mapper with claim `groups`,
  full group path on, and add to access token on.
- Add an Audience mapper with Included Custom Audience `rag-api` and add to access
  token on. Neither mapper needs to add claims to ID tokens.

The API settings below have these development defaults and can be overridden in
the existing `.env`:

```dotenv
KEYCLOAK_ISSUER=http://localhost:8086/realms/ai-learning
KEYCLOAK_AUDIENCE=rag-api
KEYCLOAK_SWAGGER_CLIENT_ID=rag-swagger
```

The issuer must match the token's `iss` exactly and be reachable from the backend
and the browser. For remote development, forward both 8011 and 8086 to your local
machine and open Swagger using `localhost`, matching the registered URLs.

Restart the API using its existing resource-limited startup procedure, passing
`--env-file .env` to uvicorn so it loads database and provider settings. Redis must
also be available for the per-user rate limiter. API startup still warms up the
RAG models; testing `/me` itself performs no inference.

Open <http://localhost:8011/docs>, click Authorize, leave the client secret empty,
and log in through Keycloak as Alice or Bob. Then execute `GET /me`. Bob should
receive his stable `user_id`, `groups: ["/Employees"]`, and realm roles. Without a
valid access token this endpoint returns 401. Redis or signing-key service
unavailability returns 503. `/health` remains unauthenticated.

The backend allows only RS256 signatures and validates issuer, audience, expiration,
issued-at, subject, and Keycloak's access-token type. Signing keys are fetched from
the configured realm with a five-second timeout and cached for five minutes.
Unknown key IDs trigger a refresh; no keys or identity URLs are taken from the user.

### Current security boundary

This stage authenticates users on the existing API routes. It does not yet add
document ACLs, tenant filtering, upload privileges, conversation ownership, or
permission-aware citations. Do not use it as a multi-user confidentiality boundary
until those protections are implemented. A valid login currently reaches the same
application data as the old API keys did.

Group and role claims are snapshots at token issuance. Local JWT verification does
not immediately detect logout, account disablement, or membership revocation. The
next authorization stage must define and enforce current-permission checks,
including saved conversations. The signing-key cache is not a permissions cache.

This service uses `start-dev` and the embedded development database. Before
production, configure HTTPS, a stable issuer hostname, and a dedicated PostgreSQL
database and credentials. Adding this container alone does not enforce application
document permissions.

Reference: [Keycloak Docker quickstart](https://www.keycloak.org/getting-started/getting-started-docker).
