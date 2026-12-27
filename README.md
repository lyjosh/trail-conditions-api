# Trail Conditions API

The FastAPI backend for Trailmark, a Washington hiking companion. It serves the spatial trail catalog, weather and route estimates, and private accounts, trips and packing checklists. The React frontend lives in `trail-conditions-web`.

See the [final project handoff](docs/HANDOFF.md) for full-stack startup and release status. See the [repository guide](docs/REPOSITORY_GUIDE.md) for file ownership, request flow, and test setup. See the [API reference](docs/API_REFERENCE.md) for endpoint contracts and [deployment](docs/DEPLOYMENT.md) for configuration and startup checks.

## Start with Docker Compose

1. Copy `.env.example` to `.env` and set `TRAIL_COMPOSE_DB_PASSWORD` to a generated URL-safe password. A 24-byte hexadecimal password works with the database URL. On systems with OpenSSL, generate one with `openssl rand -hex 24`.
2. Run `docker compose up --build --wait`. Compose starts PostGIS and Redis, upgrades the schema, seeds the catalog, and starts the API after initialization.
3. Open the API documentation at `http://127.0.0.1:8000/docs` or check readiness with `curl --fail http://127.0.0.1:8000/ready`.

The API port binds to localhost by default. `docker compose down` stops the services and preserves the database volume. When deploying the image behind a reverse proxy, terminate TLS there and configure Uvicorn to trust forwarding headers only from the proxy's address. Configure PostgreSQL and Redis URLs through the deployment environment.

## Local setup

Install Python 3.12 or newer and PostgreSQL with PostGIS. From the repository root, create and activate a virtual environment.

```sh
python -m venv .venv
source .venv/bin/activate
```

In Windows PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1`. You can also run the commands below with `.\.venv\Scripts\python.exe` in place of `python`.

```sh
python -m pip install -e '.[dev]'
```

In `psql` as a local PostgreSQL administrator, create the application role and database. The password command prompts interactively.

```sql
CREATE ROLE trail_conditions LOGIN;
\password trail_conditions
CREATE DATABASE trail_conditions OWNER trail_conditions;
\connect trail_conditions
CREATE EXTENSION IF NOT EXISTS postgis;
```

Copy `.env.example` to `.env` and set `TRAIL_DATABASE_URL` to the local database URL. URL-encode any reserved characters in the password. Then run the migrations, load the starter catalog, and start the server.

```sh
python -m alembic upgrade head
python -m trail_conditions.seed
python -m uvicorn trail_conditions.main:app --reload --no-access-log
```

The seed command can be rerun safely. It inserts missing values from the curated starter catalog, preserving existing trail, route and peak records.

## Endpoints

| Request | Result |
| --- | --- |
| `GET /trails?limit=20&offset=0` | Trails in slug order. The default page size is 50 and the maximum is 100. |
| `GET /trails/nearby?latitude=47.4347&longitude=-121.7687&radius_km=25` | Trailheads within the radius, nearest first. The radius defaults to 25 km and accepts up to 200 km. |
| `GET /trails/rattlesnake-ledge` | One trail by slug. Unknown slugs return HTTP 404. |
| `GET /trails/skyline-trail-loop/weather` | Latest station observation, 24-hour history and precipitation coverage, trailhead elevation, temperature estimates, and nearby snowpack where mapped. |
| `GET /trails/skyline-trail-loop/forecast` | Hourly NWS grid forecast with its update time. Returns HTTP 502 if NWS cannot provide a forecast. |
| `GET /trails/skyline-trail-loop/conditions` | Estimated ice, snow, and mud risk at the trailhead and high point, plus nearby wind, data freshness, and confidence. |
| `GET /trails/skyline-trail-loop/recommendations?pace_kmh=4` | Same-day daylight and hiking duration estimates, a suggested start window when supported, and clothing and equipment suggestions. |
| `GET /trails/hurricane-hill/accessibility` | Published vehicle road status for mapped trailheads. |
| `GET /health` | Process liveness. |
| `GET /ready` | PostgreSQL catalog, account and planner schema with optional Redis readiness. Returns HTTP 503 when a required check fails. |
| `GET /docs` | Interactive API documentation. |

Coordinates use WGS 84 and refer to the trailhead. Distances are total route lengths in kilometers. Elevations and cumulative gain are in meters. An unknown absolute elevation is represented by `null`.

Use `region`, `max_distance_km`, and `max_elevation_gain_m` to filter `GET /trails`. Use `sort_by` with `slug`, `name`, `distance`, or `elevation_gain`, and `sort_order=asc` or `desc`. Nearby searches in PostGIS use geodesic distances to trailheads, returned as `trailhead_distance_km`.

```sh
curl http://127.0.0.1:8000/trails/skyline-trail-loop/weather
curl http://127.0.0.1:8000/trails/skyline-trail-loop/forecast
curl http://127.0.0.1:8000/trails/skyline-trail-loop/conditions
curl http://127.0.0.1:8000/trails/skyline-trail-loop/recommendations
curl http://127.0.0.1:8000/trails/hurricane-hill/accessibility
curl 'http://127.0.0.1:8000/trails?max_distance_km=7&sort_by=distance'
curl 'http://127.0.0.1:8000/trails/nearby?latitude=47.4347&longitude=-121.7687&radius_km=25'
```

## Spatial catalog and hiking routes

Use `GET /trails/search` and `GET /peaks/search` for filtered discovery. Use `GET /trails/map` for trailheads and summits in a viewport, and request `/trails/{slug}/route` or `/trails/{slug}/elevation-profile` for selected hikes. The bundled seed has 154 hikes, 153 sourced route overlays and elevation profiles, and eight summit points. The [API reference](docs/API_REFERENCE.md#catalog-search) documents endpoint parameters and formats. The [source documentation](docs/DATA_SOURCES.md) explains licensing, attribution, coverage and local ingestion commands.

## Weather, elevation, and snowpack sources

- **National Weather Service.** Forecasts use the grid containing the trailhead. Current and historical readings come from the first usable station in the grid's NWS station list. The response identifies the station and timestamps each observation in UTC. Set `TRAIL_NWS_USER_AGENT` to identify your deployment, preferably with a contact address. [NWS API documentation](https://www.weather.gov/documentation/services-web-api)
- **USGS 3DEP.** The Elevation Point Query Service provides the trailhead terrain elevation. The API uses the catalog elevation when the provider yields no value or is unavailable, and labels which source supplied the result. [EPQS API documentation](https://epqs.nationalmap.gov/v1/docs) · [USGS elevation accuracy](https://www.usgs.gov/faqs/how-accurate-are-elevations-generated-elevation-point-query-service-national-map)
- **USDA NRCS SNOTEL.** The API uses Waterhole for Hurricane Hill and Paradise for Skyline Trail Loop. It reports the latest available daily snow depth and snow water equivalent from the last seven dates in Pacific time. Both values refer to the date shown and the named station. Snowpack is `null` when the trail has no mapping or the station has no recent reading. [USDA snow and water products](https://www.nrcs.usda.gov/programs-initiatives/sswsf-snow-survey-and-water-supply-forecasting-program/snow-and-water-products) · [AWDB API](https://wcc.sc.egov.usda.gov/awdbRestApi/swagger-ui.html)

The weather response lists failed provider components in `unavailable_components`. The precipitation summary adds non-overlapping, reported one-hour amounts and records how many hours they cover. A partial sum describes only the measured intervals. With no measurements, `measured_mm` is `null`. Trailhead and high-point air temperatures are estimates based on station elevation and a fixed 6.5 °C/km lapse rate. Local inversions and terrain can affect actual temperatures. [NOAA lapse-rate reference](https://www.weather.gov/media/zhu/ZHU_Training_Page/winds/pressure_winds/Temp_Density_Variation.pdf)

## How conditions are estimated

The conditions response describes a weather-based estimate for the latest snapshot. It uses adjusted air temperatures and recent station history for each elevation. Each risk includes a reason. The nearby wind indicator uses station measurements, and exposed parts of the route may experience different winds.

- **Ice.** Recent measured precipitation and air near or below freezing or an estimated refreeze raise the rating. The crossing detector skips readings between −0.5 and +0.5 °C and compares readings at most three hours apart. [NWS ice and refreezing reference](https://www.weather.gov/safety/winter-ice-frost)
- **Snow.** Nearby SNOTEL snow depth and snow water equivalent indicate possible snow on the route. The rating increases when the station reports at least 100 mm of depth or 25 mm of water equivalent and adjusted air is at or below 2 °C. [USDA SNOTEL measurements](https://www.nrcs.usda.gov/state-offices/montana/montana-snow-survey/frequently-asked-snow-survey-questions-montana)
- **Mud.** Measured precipitation with above-freezing air, or a thaw with nearby snowpack, raises the rating. The heavy-precipitation threshold is 10 mm measured in the prior 24 hours.
- **Wind.** The model uses sustained wind thresholds of 30 and 50 km/h and gust thresholds of 40 and 65 km/h for moderate and high ratings.

`overall` reflects the strongest hazard signal. With no elevated hazard signal, any unknown risk produces `insufficient_data`. Current station readings older than three hours and snowpack older than two Pacific calendar days are shown as stale and excluded as current evidence. Confidence reflects the number of assessed hazards, source freshness, and measured precipitation coverage. Even with complete inputs, confidence is capped at `moderate` because surface conditions are inferred.

## Same-day planning and vehicle access

The recommendation uses the current Pacific date. Astral estimates sunrise and sunset using the trailhead coordinates and an unobstructed horizon. Moving time assumes 4 km/h by default and adds one hour per 600 m of ascent. The `pace_kmh` query parameter accepts 1–8 km/h. The start window leaves 30 minutes after sunrise and before sunset. A reported vehicle closure, high estimated condition concern, or insufficient daylight can leave the window empty. The response includes the supporting conditions and access reports. [Astral documentation](https://astral.readthedocs.io/en/latest/) · [NPS Ten Essentials](https://www.nps.gov/articles/10essentials.htm)

Vehicle access uses the NPS road tables for Hurricane Hill and Skyline Trail Loop. Reports retain the agency's published text and available update dates. Variable status includes gate schedules and conditional openings. Unsupported routes or missing records return unknown status, with a source link where available. The access endpoint covers vehicle approaches to the trailhead. [Olympic road conditions](https://www.nps.gov/olym/planyourvisit/current-road-conditions.htm) · [Mount Rainier road status](https://www.nps.gov/mora/planyourvisit/road-status.htm)

## Operations

| Environment setting | Default or behavior |
| --- | --- |
| `TRAIL_DATABASE_URL` | Required for catalog-backed routes. Use a `postgresql+psycopg://` URL for a migrated PostgreSQL/PostGIS database. |
| `TRAIL_REDIS_URL` | Optional outside Compose. Enables cache and distributed rate limiting. |
| `TRAIL_WEATHER_CACHE_TTL_SECONDS` | 120 seconds. |
| `TRAIL_FORECAST_CACHE_TTL_SECONDS` | 600 seconds. |
| `TRAIL_RATE_LIMIT_REQUESTS` | 60 requests per client within a window. |
| `TRAIL_TRIP_CONDITIONS_RATE_LIMIT_REQUESTS` | 12 condition refreshes per account per window. |
| `TRAIL_RATE_LIMIT_WINDOW_SECONDS` | 60 seconds from the first request in a window. |
| `TRAIL_LOG_LEVEL` | `INFO`. JSON request logs include a request ID, route template, status, and latency. |
| `TRAIL_NWS_USER_AGENT` | Identifies the service to NWS. Set a deployment contact. |

When Redis is configured, successful weather and forecast payloads are cached. Cached weather retains its original `as_of` timestamp. Limits apply under `/trails`, with HTTP 429 and a `Retry-After` header when exceeded. During a configured Redis outage, readiness reports HTTP 503. Public trail reads continue without caching or Redis rate limits. Production account writes and authenticated trip-condition refreshes are gated, and saved plans and checklists remain accessible. An individual forecast failure returns HTTP 502. A weather or conditions request may succeed with partial evidence, as shown by its unavailable component and confidence fields. Error responses include a request ID in `X-Request-ID`.

## Starter catalog sources

- Hurricane Hill route distance and gain come from the National Park Service. Trailhead coordinates and high point come from the Washington Trails Association. [NPS hiking guide](https://www.nps.gov/olym/planyourvisit/day-hiking-at-olympic.htm) · [WTA trail guide](https://www.wta.org/go-hiking/hikes/hurricane-hill)
- Rattlesnake Ledge distance and approximate elevations come from Seattle Public Utilities. The Washington Trails Association provides the trailhead coordinates and elevation gain. [Seattle Public Utilities map](https://seattle.gov/documents/Departments/SPU/EnvironmentConservation/WaterSources/Rattlesnake-Lake-Recreation-Area_trail-map.pdf) · [WTA trail guide](https://www.wta.org/go-hiking/hikes/rattlesnake-ledge)
- Skyline Trail Loop distance, climbing gain, and the Paradise visitor center elevation come from the National Park Service. The Washington Trails Association provides the trailhead coordinates and high point. [NPS Skyline Trail](https://www.nps.gov/mora/planyourvisit/skyline-trail.htm) · [NPS Paradise trail map](https://www.nps.gov/mora/planyourvisit/upload/2019-Paradise-Area-Trails_508.pdf) · [WTA trail guide](https://www.wta.org/go-hiking/hikes/skyline-trail-loop)

## Tests

```sh
python -m pytest
```

Run the test suite with the Compose-managed PostGIS and Redis instances using `docker compose run --build --rm test`. The test service is activated explicitly and the API runtime image excludes its test dependencies.

Install the optional geospatial packages with `python -m pip install -e '.[dev,geo]'` to exercise every local adapter test. Most endpoint tests use an in-memory database and mock HTTP providers. Set `TRAIL_TEST_POSTGIS_URL` to a migrated test database for spatial discovery and concurrent password reset tests. Set `TRAIL_TEST_REDIS_URL` for live cache and rate-limit tests. See the [verification guide](docs/REPOSITORY_GUIDE.md#verification) for setup, cleanup behavior, and CI triggers. Run `python -m alembic check` to check the migrated schema against the SQLAlchemy models.

## Accounts and private trip planning

The API supports registration, sessions, preferences, email verification and password reset. Signed-in users can create, edit, complete, reopen and delete plans, manage categorized checklists, and view date-scoped forecasts and daylight information. See the [account contract](docs/API_REFERENCE.md#accounts) and [private trip endpoints](docs/API_REFERENCE.md#private-trips-and-equipment).

To test mail locally, set `TRAIL_AUTH_EMAIL_MODE=capture` in `.env` and run `docker compose --profile mail up --build --wait`. Open the [local Mailpit inbox](http://127.0.0.1:8025). Open the verification or reset link in the web application. The account pages submit the fragment token through the API. [Mailpit Docker documentation](https://mailpit.axllent.org/docs/install/docker/)
