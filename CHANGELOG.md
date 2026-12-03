# Changelog

## 0.1.0 · 2026-12-02

- Established the Washington Trail Conditions API project and five-day delivery roadmap.
- Added the FastAPI application, environment settings, PostgreSQL persistence, and Alembic migrations.
- Added a three-trail Washington starter catalog, paginated listings, and lookup by slug.
- Documented local setup and catalog provenance. Added tests for settings, database sessions, schemas, and catalog endpoints.
- Added weather and hourly forecast endpoints backed by NWS observations and forecasts, USGS trailhead elevation, and nearby USDA SNOTEL measurements where mapped.
- Added 24-hour precipitation coverage reporting and labeled elevation-adjusted temperature estimates.
- Added estimated trailhead and high-point ice, snow, and mud risk, nearby wind exposure, overall concern, and freshness and confidence indicators.
- Added PostGIS nearby search, catalog filters and sorting, same-day hiking recommendations, and supported vehicle road reports.
- Added Redis weather caching and request limits, provider retries, sanitized errors, structured request logs, and health and readiness endpoints.
- Added Docker Compose deployment and GitHub Actions tests with PostgreSQL, PostGIS, and Redis.
