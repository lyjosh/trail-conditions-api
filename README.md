# Trail Conditions API

A FastAPI service for Washington hiking trails. The foundation provides a PostgreSQL-backed catalog of trail distances, elevation gain, and trailhead locations. See [ROADMAP.md](ROADMAP.md) for the planned weather, conditions, and trip-planning features.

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

## Catalog endpoints

| Request | Result |
| --- | --- |
| `GET /trails?limit=20&offset=0` | Trails in slug order. The default page size is 50 and the maximum is 100. |
| `GET /trails/rattlesnake-ledge` | One trail by slug. Unknown slugs return HTTP 404. |
| `GET /docs` | Interactive API documentation. |

Coordinates use WGS 84 and refer to the trailhead. Distances are total route lengths in kilometers. Elevations and cumulative gain are in meters. An unknown absolute elevation is represented by `null`.

## Starter catalog sources

- Hurricane Hill route distance and gain come from the National Park Service. Trailhead coordinates and high point come from the Washington Trails Association. [NPS hiking guide](https://www.nps.gov/olym/planyourvisit/day-hiking-at-olympic.htm) · [WTA trail guide](https://www.wta.org/go-hiking/hikes/hurricane-hill)
- Rattlesnake Ledge distance and approximate elevations come from Seattle Public Utilities. The Washington Trails Association provides the trailhead coordinates and elevation gain. [Seattle Public Utilities map](https://seattle.gov/documents/Departments/SPU/EnvironmentConservation/WaterSources/Rattlesnake-Lake-Recreation-Area_trail-map.pdf) · [WTA trail guide](https://www.wta.org/go-hiking/hikes/rattlesnake-ledge)
- Skyline Trail Loop distance, climbing gain, and the Paradise visitor center elevation come from the National Park Service. The Washington Trails Association provides the trailhead coordinates and high point. [NPS Skyline Trail](https://www.nps.gov/mora/planyourvisit/skyline-trail.htm) · [NPS Paradise trail map](https://www.nps.gov/mora/planyourvisit/upload/2019-Paradise-Area-Trails_508.pdf) · [WTA trail guide](https://www.wta.org/go-hiking/hikes/skyline-trail-loop)

## Tests

```sh
python -m pytest
```

The catalog endpoint tests use an in-memory database. To check the migrated schema against the SQLAlchemy models on PostgreSQL, run `python -m alembic check` after applying migrations.
