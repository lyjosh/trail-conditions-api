# Trailmark architecture

The API repository owns the FastAPI application, PostgreSQL migrations, source imports and release handoff. The web repository owns the React application and static build. Requests enter through Vite in development and NGINX or CloudFront in a production deployment. See the [deployment guide](DEPLOYMENT.md).

| Component | Responsibility |
| --- | --- |
| `src/trail_conditions/main.py` and `api.py` | Settings, lifespan, provider clients, router registration, CORS, logging, rate limits and error handling. |
| `accounts/` | Registration, opaque cookie sessions, preferences, email verification, password reset, CSRF and exact browser origins. |
| `catalog/` and `ingest/` | Canonical trail slugs, geospatial search, viewport markers, published routes, sampled elevation profiles and reviewed imports with provenance. |
| Weather, conditions and access modules | NWS weather and hourly forecast, USGS elevation, USDA snowpack, NPS vehicle reports, estimated hazards and the public same-day planning API. |
| `trips/` | Private trip and checklist storage, conditions orchestration, date-specific daylight and scoped forecasts. Browser requests use account identity and owner-filtered queries. |
| Web `src/api/` | OpenAPI types, reusable query factories, credentials, CSRF and transport errors. |
| Web `src/features/` | Account pages, searchable catalog, MapLibre map, Recharts profile, My Trips and planner. |
| Web `deploy/` | NGINX same-origin proxy, SPA fallback, static asset caching and health endpoint. |

PostgreSQL is the system of record for catalog, routes, accounts and plans. The spatial query uses the indexed trailhead expression or peak geometry with a WGS 84 envelope. Catalog filters and bounded viewport responses preserve stable pagination. The trip write lock serializes checklist changes within one plan. A weather request releases its trip database transaction before making outbound provider calls.

Redis stores validated weather snapshots, forecast periods and fixed-window counters. Public search and trail requests use a connection-based rate limit. Account writes and provider-backed trip reads have separate budgets. Production keeps the expensive trip conditions route gated during Redis outages. Saved plans and checklist operations use PostgreSQL and continue independently. [Operations](OPERATIONS.md)

Provider data stays separate by evidence type. Current observations, snowpack, estimated hazards and officially reported access describe recent or published evidence. Hourly periods and astronomical daylight are scoped to the selected date. The same-day recommendation depends on current Pacific-date evidence. Every provider can fail independently, and the trip deadlines bound the wait.

The frontend uses React Router, TanStack Query and MapLibre. Private queries are keyed by account ID and kept in memory. Trail detail, account and trip routes load on demand. Map position and controls stay in MapLibre, which requests debounced viewport overlays. The list works independently from WebGL. See the [schema](DATABASE_SCHEMA.md), [API reference](API_REFERENCE.md), and [repository guide](REPOSITORY_GUIDE.md).
