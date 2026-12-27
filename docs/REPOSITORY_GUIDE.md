# Repository guide

## Application code

The modules below are relative to [`src/trail_conditions`](../src/trail_conditions). Start with `main.py` when tracing a request or changing service wiring.

| Files | What they own |
| --- | --- |
| `main.py`, `api.py`, `config.py` | The FastAPI app factory, public router composition, provider and Redis lifespan, and typed `TRAIL_` environment settings. |
| `database.py`, `models.py`, `schemas.py`, `trails.py` | The SQLAlchemy engine and request sessions, trail table and geography expression, response models, and catalog and nearby queries. |
| `trips/` | Owner-scoped trip, checklist and conditions endpoints, plan estimates and warning evidence. |
| `catalog/` | PostGIS route, point and profile models, public text search, viewport markers and route and profile endpoints. |
| `ingest/` | Local vector, GPX, OSM and DEM adapters, route assembly, validation and transactional imports. |
| `seed.py`, `data/washington_trails.json`, `data/washington_spatial_starter.json` | Starter records and insertion of missing trails, routes, peaks and profiles. Update the [source documentation](DATA_SOURCES.md) when changing these records. |
| `weather_routes.py`, `weather.py`, `http_client.py` | Weather and forecast endpoints, provider orchestration, shared timeouts and retries, and explicit upstream errors. |
| `nws.py`, `elevation.py`, `snowpack.py`, `temperature.py`, `precipitation.py` | Provider parsing, normalized weather and snowpack, trailhead elevation, lapse-rate estimates, and measured precipitation coverage. |
| `conditions_routes.py`, `conditions.py`, `condition_rules.py`, `condition_quality.py` | Conditions endpoint, trailhead and high-point evaluation, hazard thresholds, freshness, and confidence. See [condition estimates](../README.md#how-conditions-are-estimated). |
| `planning_routes.py`, `daylight.py`, `planning.py`, `recommendations.py`, `access.py`, `roads.py` | Same-day planning and access endpoints, Pacific solar times, hike duration and daylight windows, equipment suggestions, and NPS road status. |
| `redis_store.py`, `weather_cache.py`, `rate_limit.py` | Optional Redis connection, validated weather cache, and fixed-window trail limits. Account writes reuse the limiter with a separate policy. |
| `health.py`, `errors.py`, `request_logging.py` | Liveness, readiness, public failure responses, and request IDs and structured logs. |
| `accounts/routes.py`, `accounts/dependencies.py`, `accounts/schemas.py`, `accounts/security.py` | Account endpoints, session-based identity dependencies, input and output validation, and browser write checks and throttling. |
| `accounts/models.py`, `accounts/passwords.py`, `accounts/sessions.py`, `accounts/recovery.py`, `accounts/email.py` | Account persistence, password hashing, session issuance and revocation, recovery token issuance and redemption, and SMTP delivery. |

Trail endpoints load a typed catalog record before waiting on upstream data. Weather requests combine station observations, snowpack where mapped, and trailhead elevation. Conditions apply local rules to that snapshot. Recommendations combine the conditions estimate with road status and daylight. The private planner additionally scopes its forecast and daylight calculations to the saved trip date. The API reference describes responses for unavailable inputs. [API reference](API_REFERENCE.md)

## Database, configuration, and delivery

| Files | What they own |
| --- | --- |
| [`alembic.ini`](../alembic.ini), [`migrations`](../migrations) | Alembic configuration, model metadata wiring, revision template, and ordered schema revisions. Online migrations use `TRAIL_DATABASE_URL`. Drift checks are scoped to application tables because extension schemas can appear on the search path. |
| [`pyproject.toml`](../pyproject.toml), [`MANIFEST.in`](../MANIFEST.in) | Python version, runtime and developer dependencies, package discovery, bundled catalog JSON, pytest defaults, and extra source distribution files. |
| [`.env.example`](../.env.example), [`.gitignore`](../.gitignore), [`.dockerignore`](../.dockerignore) | Local setting examples and exclusions for the Git checkout and container build context. Keep local credentials in environment variables or the ignored `.env` file. |
| [`Dockerfile`](../Dockerfile), [`compose.yaml`](../compose.yaml) | Non-root runtime and test images, local PostGIS and Redis, migration and seed startup, and optional Mailpit and test services. See [deployment](DEPLOYMENT.md). |
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | Python 3.12 and 3.13 verification against live PostGIS and Redis, plus a Compose readiness and seeded discovery smoke test. Runs for pull requests and pushes to `main`. |

## Verification

Install the developer and geospatial test dependencies with `python -m pip install -e '.[dev,geo]'` and run `python -m pytest` from the repository root. The [test directory](../tests) groups coverage by feature. Shared fixtures in `tests/conftest.py` build an in-memory SQLite catalog and HTTPX ASGI client. Provider tests inject HTTP responses, and most Redis tests use a fake Redis instance.

| Integration setting | Setup and coverage |
| --- | --- |
| `TRAIL_TEST_POSTGIS_URL` | Point at a disposable PostgreSQL/PostGIS test database with `alembic upgrade head` applied. The discovery tests build temporary indexed catalogs and exercise search, GeoJSON viewport, nearby, route and profile requests. Import tests check rollback, idempotence and duplicate constraints. The account integration test creates a unique user, races two reset requests, verifies session revocation, and deletes the user in cleanup. |
| `TRAIL_TEST_REDIS_URL` | Point at a test Redis instance. The live cache and rate-limit test uses unique keys with expiration. |

With either integration variable unset, the corresponding tests skip. `docker compose run --build --rm test` supplies both URLs and starts the dependencies. Run `python -m alembic check` with `TRAIL_DATABASE_URL` pointing at the migrated database when checking schema drift.

## Project history

The [release roadmap](../ROADMAP.md), [development log](../DEVELOPMENT_LOG.md), and [changelog](../CHANGELOG.md) record the original API's milestones and release. The [hiking companion plan](DEVELOPMENT_PLAN.md) and [handoff](HANDOFF.md) record the follow-on work. [AGENTS.md](../AGENTS.md) describes the scheduled development workflow. [LICENSE](../LICENSE) contains the repository license.
