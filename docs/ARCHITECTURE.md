# Hiking companion architecture

The backend repository owns the FastAPI modular monolith, database migrations, and project handoff. The sibling web repository owns the React application beginning in Session 3. PostgreSQL is the system of record. Redis holds ephemeral cache and rate-limit state. Avoid paid infrastructure during development.

The [repository guide](REPOSITORY_GUIDE.md) maps the shipped modules to their entry points and tests.

## Existing foundation

FastAPI composes catalog, weather, conditions, planning, and operational routers. Reuse the request-scoped SQLAlchemy session, typed settings, Alembic chain, provider clients, Redis integration, centralized errors, and request-ID logging. Preserve routes and payloads on the public API.

The catalog uses the trail slug as its primary key. It has GiST expressions for trailhead radius and viewport searches, sourced route geometry and named summit points in WGS 84, and derived elevation profiles. New route and peak APIs keep provenance attached to geographic records. Source adapters stage candidates for explicit review before publication.

The weather layer combines NWS observations and forecasts, USGS elevation with catalog fallback, and USDA snowpack for mapped trails. Conditions infer risk and expose evidence freshness, incomplete inputs, and confidence. Access reports preserve agency text for supported NPS vehicle approaches. Planning responses use the current Pacific date. User-selected trip dates will live in a separate planning module and cannot inherit same-day estimates as future predictions.

## Module ownership

| Boundary | Responsibility |
| --- | --- |
| Application composition | Settings, lifespan, router registration, operational middleware and errors |
| Accounts | Registration, sessions, account preferences, email verification and recovery |
| Trail catalog | Canonical trails, routes, trailheads, peaks, search and spatial queries |
| Ingestion | Source adapters, geometry validation, elevation processing and provenance |
| Conditions | Existing provider integrations, cache, weather-derived estimates and access |
| Trips | Owner-scoped trips, checklists and date-aware presentation of evidence |
| React | Public explore and trail details, account routes, and protected trip tools |

The public API remains accessible to guests. Private endpoints obtain identity from the accounts module and enforce ownership at the query boundary. Use same-origin hosting or an explicit credentialed CORS allowlist. Keep frontend server state in TanStack Query and viewport/camera state in MapLibre. Future AWS deployment targets S3/CloudFront, ECS, RDS with PostGIS, ElastiCache, Secrets Manager and CloudWatch.

## Baseline verification

At 5eda83f, Python 3.13.9 reported 115 passed and 2 skipped. The skips required local PostGIS and Redis integration URLs. The web checkout contained only LICENSE and there was no previous hiking companion handoff.
