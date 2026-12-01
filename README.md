# Trail Conditions API

A FastAPI service for Washington hiking trails. It serves a PostgreSQL-backed trail catalog, nearby weather observations, hourly forecasts, elevation and surface condition estimates, and available snowpack readings. The remaining trip-planning and production features are in the [roadmap](ROADMAP.md).

## Local setup

Install Python 3.12 or newer and PostgreSQL. From the repository root, create and activate a virtual environment.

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
```

Copy `.env.example` to `.env` and set `TRAIL_DATABASE_URL` to the local database URL. URL-encode any reserved characters in the password. Then run the migrations, load the starter catalog, and start the server.

```sh
python -m alembic upgrade head
python -m trail_conditions.seed
python -m uvicorn trail_conditions.main:app --reload
```

The seed command can be rerun safely. It inserts only slugs missing from the database.

## Endpoints

| Request | Result |
| --- | --- |
| `GET /trails?limit=20&offset=0` | Trails in slug order. The default page size is 50 and the maximum is 100. |
| `GET /trails/rattlesnake-ledge` | One trail by slug. Unknown slugs return HTTP 404. |
| `GET /trails/skyline-trail-loop/weather` | Latest station observation, 24-hour history and precipitation coverage, trailhead elevation, temperature estimates, and nearby snowpack where mapped. |
| `GET /trails/skyline-trail-loop/forecast` | Hourly NWS grid forecast with its update time. Returns HTTP 502 if NWS cannot provide a forecast. |
| `GET /trails/skyline-trail-loop/conditions` | Estimated ice, snow, and mud risk at the trailhead and high point, plus nearby wind, data freshness, and confidence. |
| `GET /docs` | Interactive API documentation. |

Coordinates use WGS 84 and refer to the trailhead. Distances are total route lengths in kilometers. Elevations and cumulative gain are in meters. An unknown absolute elevation is represented by `null`.

```sh
curl http://127.0.0.1:8000/trails/skyline-trail-loop/weather
curl http://127.0.0.1:8000/trails/skyline-trail-loop/forecast
curl http://127.0.0.1:8000/trails/skyline-trail-loop/conditions
```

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

## Starter catalog sources

- Hurricane Hill route distance and gain come from the National Park Service. Trailhead coordinates and high point come from the Washington Trails Association. [NPS hiking guide](https://www.nps.gov/olym/planyourvisit/day-hiking-at-olympic.htm) · [WTA trail guide](https://www.wta.org/go-hiking/hikes/hurricane-hill)
- Rattlesnake Ledge distance and approximate elevations come from Seattle Public Utilities. The Washington Trails Association provides the trailhead coordinates and elevation gain. [Seattle Public Utilities map](https://seattle.gov/documents/Departments/SPU/EnvironmentConservation/WaterSources/Rattlesnake-Lake-Recreation-Area_trail-map.pdf) · [WTA trail guide](https://www.wta.org/go-hiking/hikes/rattlesnake-ledge)
- Skyline Trail Loop distance, climbing gain, and the Paradise visitor center elevation come from the National Park Service. The Washington Trails Association provides the trailhead coordinates and high point. [NPS Skyline Trail](https://www.nps.gov/mora/planyourvisit/skyline-trail.htm) · [NPS Paradise trail map](https://www.nps.gov/mora/planyourvisit/upload/2019-Paradise-Area-Trails_508.pdf) · [WTA trail guide](https://www.wta.org/go-hiking/hikes/skyline-trail-loop)

## Tests

```sh
python -m pytest
```

The endpoint tests use an in-memory database and exercise provider integrations through mock HTTP responses. To check the migrated schema against the SQLAlchemy models on PostgreSQL, run `python -m alembic check` after applying migrations.
