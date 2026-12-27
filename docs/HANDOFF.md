# Trailmark final project handoff

Session 5 completed the scheduled development sequence. The API and web repositories are on local `codex/hiking-companion-session-5` branches. The [release report](sessions/SESSION_05.md) lists the work and commits for all five sessions. The application is ready for deployment preparation. Production Docker and hosted CI still require runtime verification.

## Run the application

Put the checkouts side by side. Set `TRAIL_COMPOSE_DB_PASSWORD` in the API `.env`, then run the following from `trail-conditions-web`.

```sh
docker compose up --build --wait
```

Open [Trailmark](http://127.0.0.1:5173) and [interactive API docs](http://127.0.0.1:8000/docs). To serve the compiled frontend locally, use `docker compose -f compose.yaml -f compose.production.yaml up --build --wait`.

For native development, install Python 3.12 or later, PostgreSQL/PostGIS, Node 24 and pnpm 11.25. Set `TRAIL_DATABASE_URL` to a PostgreSQL psycopg URL and run the commands from the API checkout. [Database setup](../README.md#local-setup)

```sh
python -m pip install -e '.[dev,geo]'
python -m alembic upgrade head
python -m trail_conditions.seed
python -m uvicorn trail_conditions.main:app --no-access-log
```

Run `pnpm install --frozen-lockfile` and `pnpm dev` from the web checkout. The development proxy defaults to `http://127.0.0.1:8000` and can be changed with `TRAIL_API_TARGET`. Use the same loopback hostname for web and API.

## Settings and schema

| Area | Configuration |
| --- | --- |
| PostGIS | Alembic head is `0005`. The seed adds four hikes, three mapped routes and profiles, and eight summit points. Downgrading to `0004` deletes saved trips and checklists. |
| Authentication | Production requires `TRAIL_ENVIRONMENT=production`, HTTPS, explicit `TRAIL_AUTH_ALLOWED_ORIGINS` and `TRAIL_REDIS_URL`. Use `TRAIL_AUTH_EMAIL_MODE=capture` and the Mailpit profile for local email. For a deployment configure the web origin and STARTTLS SMTP settings. |
| Trips | `TRAIL_TRIP_ESSENTIALS` customizes the template. `TRAIL_TRIP_CONDITIONS_RATE_LIMIT_REQUESTS` defaults to 12 requests per user per `TRAIL_RATE_LIMIT_WINDOW_SECONDS`. |
| Providers | Set an operational `TRAIL_NWS_USER_AGENT`. Web basemap and elevation settings are public `VITE_*` build variables. Review provider coverage and attribution before publishing. |
| Integration tests | `TRAIL_TEST_POSTGIS_URL` and `TRAIL_TEST_REDIS_URL` opt into live service tests. Use a disposable database. In the web checkout, `TRAIL_LIVE_API=1` enables the seeded API tests. Set `TRAIL_TEST_WEB_URL` to a running compiled app for proxy validation. |

See the [environment example](../.env.example), [schema](DATABASE_SCHEMA.md), [source import and licensing instructions](DATA_SOURCES.md), [API reference](API_REFERENCE.md), [operational signals](OPERATIONS.md) and [AWS deployment runbook](DEPLOYMENT.md).

## Troubleshooting and outstanding checks

- If readiness returns 503, check the API database URL and `alembic current`. Then inspect Redis availability if configured. Readiness expects the account, catalog and planner tables.
- For a rejected browser write, check the exact browser origin, credentials and `X-CSRF-Protection: 1`. For a missing production cookie, confirm HTTPS and that the origin sees the expected browser host.
- If trip conditions are partial, inspect the forecast status and the timestamps and source labels in the planner. Refresh from the official land manager before travel. A missing 3D tile source falls back to 2D, and the trail list remains available without WebGL.
- The native compiled frontend and proxy passed with PostgreSQL and the seeded API. Live Redis, Linux container builds and startup, production SMTP, deployed TLS, and hosted CI have no observed Session 5 runtime results. Verify those checks before a public rollout.
