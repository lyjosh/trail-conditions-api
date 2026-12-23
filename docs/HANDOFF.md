# Hiking companion handoff

## Last completed session

Session 2, the spatial trail database and geospatial services, is recorded in [SESSION_02.md](sessions/SESSION_02.md). Work is on `codex/hiking-companion-session-2` in `trail-conditions-api`. The penultimate commit is `9e41bdb8f213786992bfdb8be4dd16d2332deb3e`. Read the final handoff commit with `git log -1 --format="%H %s"` at the Session 2 tip. The sibling `trail-conditions-web` repository is on `main` and contains a license.

## Start the API

From `trail-conditions-api`, copy `.env.example` to `.env` for a fresh checkout and set `TRAIL_COMPOSE_DB_PASSWORD` to a generated URL-safe password. Reuse the existing database password if the named volume has already been initialized.

```powershell
docker compose up --build --wait
Invoke-RestMethod http://127.0.0.1:8000/ready
docker compose run --build --rm test
```

Open [interactive API docs](http://127.0.0.1:8000/docs). For native startup with PostgreSQL/PostGIS and the Python environment configured, run the following commands. See the [local setup instructions](../README.md#local-setup).

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m trail_conditions.seed
.\.venv\Scripts\python.exe -m uvicorn trail_conditions.main:app --no-access-log
```

## Configuration

| Setting | Usage |
| --- | --- |
| `TRAIL_COMPOSE_DB_PASSWORD` | Required by Compose. Keep it out of Git. |
| `TRAIL_DATABASE_URL` | Required for native startup. Use a PostgreSQL URL with the psycopg driver and a role with access to the migrated database. |
| `TRAIL_REDIS_URL` | Set automatically in Compose. Required in production. Development can run with Redis features disabled. |
| `TRAIL_ENVIRONMENT` | Defaults to `development`. Use `production` behind HTTPS. |
| `TRAIL_AUTH_ALLOWED_ORIGINS` | JSON list of exact browser origins. Production requires explicit HTTPS origins. |
| `TRAIL_AUTH_SESSION_TTL_SECONDS`, `TRAIL_AUTH_RATE_LIMIT_REQUESTS`, `TRAIL_AUTH_RATE_LIMIT_WINDOW_SECONDS` | Optional session and rate-limit controls. See [.env.example](../.env.example). |
| `TRAIL_AUTH_EMAIL_MODE`, `TRAIL_AUTH_WEB_ORIGIN` | Email is disabled by default. Use `capture` and `docker compose --profile mail up --build --wait` for [local Mailpit](http://127.0.0.1:8025). The web origin must be on the allowlist when email is enabled. |
| `TRAIL_AUTH_EMAIL_FROM`, `TRAIL_AUTH_SMTP_HOST`, `TRAIL_AUTH_SMTP_PORT`, `TRAIL_AUTH_SMTP_USERNAME`, `TRAIL_AUTH_SMTP_PASSWORD` | Configure real deployment SMTP with `TRAIL_AUTH_EMAIL_MODE=smtp`. The client requires STARTTLS. The local capture container needs no credentials. |
| `TRAIL_AUTH_RESET_TTL_SECONDS`, `TRAIL_AUTH_VERIFY_TTL_SECONDS` | Optional reset and verification link lifetimes. |
| `TRAIL_TEST_POSTGIS_URL`, `TRAIL_TEST_REDIS_URL` | Opt in to service integration tests against local test services. |
| `TRAIL_NWS_USER_AGENT` | Set an identifiable deployment contact when calling NWS. |

## State and verification

- Alembic head is `0004`. Chain `0001` through `0003` retains original trail geography and accounts. Clean install, downgrade to `0003`, re-upgrade, and both Alembic drift checks passed. The earlier upgrade from populated `0003` preserved the starter records.
- Final local verification reported 158 passed and one live Redis skip with PostGIS. Without integration URLs, 150 passed and nine skipped. Native HTTP readiness, catalog, viewport, route and profile smoke tests passed. The wheel build and Compose configuration passed. Docker engine and live Redis remain unavailable on this workstation.
- The fresh seed creates four hikes, three routes, eight summit points and three elevation profiles. It leaves preexisting trails, routes and peaks in place. Install `.[dev,geo]` to run adapter tests. The API runtime and default seed do not require the optional geospatial toolchain.

## Frontend contracts

| Feature | Contract |
| --- | --- |
| Explore search | `/trails/search` and `/peaks/search` return `items, total, limit, offset`. Filters, sorting and response fields are documented in the [API reference](API_REFERENCE.md#catalog-search). Render nullable difficulty or summit elevation as unavailable. |
| Viewport | `/trails/map` returns WGS 84 GeoJSON Points in longitude–latitude order. Use feature IDs or `properties.kind` and `slug` for selection. Each group is capped and the payload marks truncation. |
| Selected trail | `/trails/{slug}` retains published statistics. `/trails/{slug}/route` returns GeoJSON LineString and measured distance in meters. `/trails/{slug}/elevation-profile` includes distance and elevation samples in meters plus derived statistics and provenance. Use initial and terminal coordinates from the stored itinerary. |
| Missing assets | Hurricane Hill, Rattlesnake Ledge and Nisqually Vista have route and profile data. Skyline Trail Loop still has a trailhead and published statistics. A known trail without route or profile responds with an asset-specific 404. |
| Attribution | Credit Washington RCO and land managers for bundled route overlays. Display USGS GNIS and 3DEP attribution for their data. Keep basemap and DEM attribution visible. Route overlays serve informational planning and are not turn-by-turn navigation. [Source details](DATA_SOURCES.md#bundled-washington-spatial-supplement) |
| Conditions and access | Existing trail responses expose provider timestamps, explicit failures, confidence and published road reports. Same-day recommendation responses apply to the current Pacific date. |
| Login | Keep web and API on the same site and use the same local hostname, for example `http://127.0.0.1:5173` and `http://127.0.0.1:8000`. Send credentials and `X-CSRF-Protection: 1` on account writes. Use `GET /auth/me` for session state. `CurrentUser` remains available for protected backend routes. |
| Verification and recovery | Email links use fragments on `/verify-email` and `/reset-password`. Read and clear the fragment, then submit the token in JSON. Verification requires the recipient's session. Use the Mailpit profile for local tests. Production SMTP, durable delivery retries and scheduled credential cleanup remain outstanding. |

## Session 3 objectives

Initialize the React and TypeScript frontend in the web repository. Add responsive navigation and account pages, a typed credentialed API client, TanStack Query and protected routes. Build exploration around MapLibre with an environment-configured basemap and compatible raster DEM, real 2D/3D terrain switching, viewport features, marker clustering and synchronized trail selection. Display actual routes and sourced elevation profiles on trail detail pages. Use missing-data states for Skyline and other unavailable assets. Add the authenticated Add to Trip entry point, leaving persistent trip creation to Session 4. Complete builds, responsive checks, frontend tests and the Session 3 handoff.
