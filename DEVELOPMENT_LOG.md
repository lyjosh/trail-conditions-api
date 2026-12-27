# Development log

Entries list completed tasks in order. Remaining work is the unlisted portion of the current day and the subsequent days in ROADMAP.md.

## Day 1 · Foundation · November 28, 2026

1. Created the Python package and checked in the roadmap and project instructions. Reviewed Git history and confirmed the checkout was clean. The package has no runtime dependencies yet.
2. Declared Python 3.12+ and separate runtime and test dependencies. Created a Windows virtual environment with Python 3.13.9 and verified the editable install and dependency consistency with `pip check`.
3. Added a FastAPI application factory and OpenAPI smoke test. Pytest passed (1 test). Starlette emitted a warning about its TestClient HTTP package.
4. Added environment and dotenv settings with redacted database credentials, plus the tracked example environment file. Pytest passed (2 tests).
5. Added the SQLAlchemy trail catalog and validated API schema. Trailhead coordinates use WGS 84, route distance uses kilometers, and elevations use meters. Absolute elevations may be unknown. Pytest passed (3 tests).
6. Configured PostgreSQL with psycopg, pool connection checks and a bounded connection timeout. A live PostgreSQL 17.12 connection returned SELECT 1. Pytest passed (7 tests).
7. Added request-scoped SQLAlchemy sessions backed by a process-wide pool. Verified that teardown rolls back uncommitted work after a failure. Pytest passed (8 tests).
8. Added Alembic and the initial trail schema revision. On PostgreSQL 17.12, upgraded to head, downgraded to base, upgraded again, and confirmed Alembic found no schema drift. Pytest passed (8 tests).
9. Bundled three sourced Washington trails spanning the Olympic Peninsula, Snoqualmie Valley, and Mount Rainier. The PostgreSQL seed command inserted three records on the first run and zero on the second. Pytest passed (9 tests).
10. Added GET /trails with bounded pagination and deterministic slug order. ASGI tests cover pagination order and invalid parameters. Pytest passed (11 tests).
11. Added GET /trails/{slug} with a documented 404 response. ASGI tests cover lookup, missing elevations, and missing records. Pytest passed (13 tests).
12. Documented PostgreSQL setup, example requests, and catalog sources, and expanded the foundational tests. Pytest passed (14 tests, no warnings). Verified list, detail, and missing-slug responses against the migrated, seeded PostgreSQL 17.12 database. Day 1 complete. Day 2 begins with the shared async HTTP client.

## Day 2 · External data · November 29, 2026

1. Promoted HTTPX to a runtime dependency and added an asynchronous JSON transport that reports provider failures with explicit errors. Pytest: 17 passed.
2. Integrated the public NWS point lookup with the required User-Agent and restricted follow-up requests to the official HTTPS origin. Verified a live Washington point returned its grid links. Pytest: 19 passed.
3. Added latest observations from the first usable NWS-listed station, with station identity, observation timestamp, units, and nullable readings. Checked a live response for the Rattlesnake Ledge grid. Pytest: 20 passed.
4. Added timestamped NWS hourly periods with temperatures, precipitation probability, and wind in metric units. Checked the live SI forecast payload for Rattlesnake Ledge. Pytest: 21 passed.
5. Added time-bounded NWS observation history with chronological ordering, timestamp deduplication, and bounded same-origin pagination. Pytest: 22 passed.
6. Integrated USGS 3DEP EPQS for WGS 84 trailhead coordinates and metric elevation. A live Rattlesnake Ledge lookup returned a numeric point elevation. Missing or implausible values remain unreported. Pytest: 26 passed.
7. Added a fixed 6.5 °C/km lapse-rate estimate for uphill and downhill temperature differences. Missing inputs stay missing. Pytest: 32 passed.
8. Added recent precipitation totals from non-overlapping hourly observations. Coverage explicitly distinguishes missing, partial, complete, and measured zero. Pytest: 34 passed.
9. Integrated daily USDA AWDB snow depth and snow water equivalent. Verified live metadata and readings for Waterhole near Hurricane Hill and Paradise near Skyline Trail Loop. Other trails have no snow station mapping. Pytest: 36 passed.
10. Composed provider results into typed weather and forecast inputs with UTC timestamps, metric units, explicit source failures, labeled temperature estimates, and a documented catalog elevation fallback. Pytest: 37 passed.
11. Exposed weather and forecast routes with a lifespan-managed HTTP client. Catalog reads release the database connection before provider requests. Unknown trails return 404 and upstream forecast failures return 502. Pytest: 38 passed.
12. Documented provider contracts, outage behavior, and endpoint examples. Added integrated endpoint and same-origin link tests. The live PostgreSQL smoke test returned HTTP 200 for both endpoints, with NWS history and hourly forecasts, Paradise SNOTEL data, USGS elevation at Rattlesnake Ledge, and catalog fallback after a Skyline USGS timeout. Pip check found no broken dependencies. Day 2 complete. Day 3 begins with the conditions engine. Pytest: 40 passed.

## Day 3 · Conditions · November 30, 2026

1. Established a pure conditions engine over the normalized weather snapshot. Its response identifies itself as an estimate and preserves the observation station and unavailable components. Pytest: 41 passed.
2. Added explicit freezing, near-freezing, above-freezing, and unknown air-temperature bands using Celsius. Pytest: 47 passed.
3. Added elevation-adjusted thaw and refreeze counts. A half-degree deadband limits noise, and readings over three hours apart do not establish a transition. Pytest: 49 passed.
4. Estimated ice from adjusted near-freezing or refreezing air and measured station precipitation. Missing moisture or incomplete dry coverage cannot establish low ice risk. Pytest: 51 passed.
5. Added snow assessment using nearby SNOTEL depth and water equivalent with adjusted air temperature at the evaluation location. Missing or partial readings are never treated as zero. Pytest: 52 passed.
6. Added mud estimates from reported station precipitation and possible meltwater, with unknown retained when warmth or moisture evidence is inadequate. Pytest: 53 passed.
7. Added NWS gust normalization and a wind exposure indicator based on nearby station sustained wind and gust readings. Pytest: 59 passed.
8. Assembled separate trailhead and high-point temperature, freeze-thaw, and surface-hazard estimates. Kept station wind separate and exposed the estimated temperature difference. Pytest: 60 passed.
9. Added an overall concern classification that preserves elevated or high detected hazards and uses insufficient data when unknowns prevent a lower-concern estimate. Pytest: 65 passed.
10. Reported current and historical station freshness and nearby snowpack dates. Excluded stale or future current readings and snowpack from the estimate. Confidence reflects rated hazards, freshness, precipitation coverage, and provider failures. Pytest: 66 passed.
11. Exposed GET /trails/{slug}/conditions on the existing catalog and weather dependencies. Unknown slugs return 404; provider outages return explicit unavailable components and a partial estimate. Pytest: 67 passed.
12. Added complete dry coverage, freshness-boundary, and provider-to-endpoint tests and documented the model thresholds. Live PostgreSQL and provider smoke tests returned 200 for Skyline Trail Loop and 404 for an unknown trail. The live result reported a USGS elevation outage with catalog fallback and low confidence. Day 3 complete. Day 4 begins with sunrise and sunset calculations. Pytest: 72 passed.

## Day 4 · Planning · December 1, 2026

1. Added Astral sunrise and sunset estimates at trailhead coordinates with Pacific local dates and daylight-saving offsets. Pytest: 75 passed.
2. Added total and remaining daylight in whole minutes, bounded by sunrise and sunset with unavailable solar times propagated. Pytest: 76 passed.
3. Added a moving-time estimate with a configurable horizontal pace and one hour per 600 meters of cumulative ascent. Pytest: 80 passed.
4. Added a same-day start window with a 30-minute buffer at sunrise and sunset. The window is absent when the estimated duration cannot fit. Pytest: 81 passed.
5. Added baseline layers and weather protection plus extra insulation for cold or incomplete route temperature evidence. Pytest: 84 passed.
6. Added basic navigation, illumination, and supplies with condition-triggered traction or footwear suggestions. Pytest: 86 passed.
7. Integrated official NPS road status tables for Olympic and Mount Rainier with exact segment matching and conservative status normalization. Verified the live HTML structure for both sources. Pytest: 89 passed.
8. Mapped park trails to their required road segments and summarized vehicle access. Known closures remain visible when other segments are unknown, and unsupported trails are distinguished from upstream failures. Pytest: 91 passed.
9. Added PostGIS geography distance and indexed radius search in kilometers. Verified upgrade, index downgrade and re-upgrade, schema drift, and nearest-first API results on PostgreSQL 17.12 with PostGIS 3.7. Pytest: 91 passed.
10. Added case-insensitive region, maximum route distance and cumulative ascent filters, plus controlled sorting and stable pagination. Pytest: 93 passed.
11. Exposed same-day hiking recommendations and official vehicular access reports. Published closures and high weather concern suppress the suggested daylight window while preserving planning data. Pytest: 94 passed.
12. Documented PostGIS setup, discovery filters, access coverage, and daylight assumptions. All 97 tests passed with PostgreSQL/PostGIS enabled. Live NPS checks returned usable reports for both parks, and the live Hurricane Hill recommendation withheld a start window after a reported road closure. No broken package requirements. Day 4 complete. Day 5 begins with Redis integration. Pytest: 96 passed, 1 skipped.

## Day 5 · Production · December 2, 2026

1. Added optional Redis with redacted configuration, bounded network timeouts, and lifespan-managed connection cleanup. Default pytest: 98 passed, 1 skipped.
2. Added cache-aside Redis storage for validated weather and forecast responses. Catalog coordinate and elevation changes naturally invalidate keys, and degraded provider results bypass storage. Default pytest: 100 passed, 1 skipped.
3. Set configurable, bounded TTLs of two minutes for weather snapshots and ten minutes for forecasts. Cached weather retains its original observation reference timestamp. Default pytest: 101 passed, 1 skipped.
4. Added per-client Redis fixed-window limits with atomic updates and Retry-After responses. Docs and health paths are exempt, and the limiter uses the connection identity provided by the server. Default pytest: 103 passed, 1 skipped.
5. Applied a four-second HTTPX phase timeout and 12-second overall deadline per provider request. Transient HTTP or transport failures receive at most one retry and longer Retry-After directives are respected. Default pytest: 106 passed, 1 skipped.
6. Centralized provider, database, and unexpected failure responses while preserving the existing HTTP detail format and hiding connection and query internals. Default pytest: 108 passed, 1 skipped.
7. Added structured request logs with request IDs, route templates, status, and latency. Raw paths and query strings are omitted from application request logs. Default pytest: 110 passed, 1 skipped.
8. Added liveness independent of providers and readiness that checks the migrated PostgreSQL catalog and Redis when configured. Default pytest: 112 passed, 1 skipped.
9. Added a non-root API image and a Compose stack with PostGIS, Redis, a migration-and-seed service, and readiness-based startup. Compose config validation passed. Container execution is covered by the hosted CI step because this workstation has no Docker daemon. Default pytest: 112 passed, 1 skipped.
10. Configured GitHub Actions for Python 3.12 and 3.13 with real Redis and PostGIS services, migration verification, and Compose deployment smoke tests. Live service tests can also run locally against explicitly configured test URLs. Default pytest: 112 passed, 2 skipped.
11. Documented Compose deployment, settings, operations endpoints, cache and rate limit behavior, API examples, and how to enable both integration tests. Default pytest: 112 passed, 2 skipped.
12. Prepared the 0.1.0 changelog, source archive and wheel. The local PostgreSQL/PostGIS run passed 113 tests with 93 percent statement coverage; real Redis is exercised in CI. Live health, readiness, catalog, and conditions requests returned HTTP 200. Hosted preflight passed Compose and exposed a schema-check failure. Scoped Alembic to application tables and verified the check locally with an unrelated schema on the search path. Day 5 complete and autonomous development ends here. Default pytest: 112 passed, 2 skipped.

## Code review · December 22, 2026

1. Fixed HTTP 200 responses for empty or entirely invalid NWS hourly forecasts. Both cases now return the documented HTTP 502, and forecast validation rejects empty cached payloads. Both endpoint regressions reproduced before the fix. Focused pytest passed 13 tests. Full pytest passed 114 tests with 2 skips because no PostGIS or Redis integration URLs were configured.
2. Preserved positive precipitation totals below 0.005 mm by summing without two-decimal rounding, so conditions rules can distinguish small measured amounts from dry intervals. The regression reproduced before the fix. Focused pytest passed 34 tests. Full pytest passed 115 tests with the same 2 integration skips. Pip check found no broken requirements.

## Hiking companion · Session 1

The separate hiking companion roadmap begins after the Trail Conditions API release. The [Session 1 report](docs/sessions/SESSION_01.md) records its ten tasks, commit history, verification and blockers. See the [current handoff](docs/HANDOFF.md) before beginning Session 2.

## Documentation audit

Added a [repository guide](docs/REPOSITORY_GUIDE.md) and reconciled the README, architecture, API reference, deployment guide, and session handoff with the tracked implementation. Verified relative documentation links and ran pytest (132 passed, 3 skipped because live PostGIS and Redis test URLs were unset). Git whitespace checks passed.

## Hiking companion · Session 2

Added the PostGIS catalog revision, explicit GIS and OSM ingestion, reviewed route assembly, DEM-based profiles and the public search and map contract. Native PostgreSQL/PostGIS validation passed 158 tests with one live Redis skip. The [session report](docs/sessions/SESSION_02.md) records the ten tasks, source decisions and blockers. See the [current handoff](docs/HANDOFF.md) for the Session 3 frontend contract.

## Hiking companion · Session 4 · December 26, 2026

Added private trip and equipment storage at Alembic `0005`, owner-scoped endpoints, and a conditions-aware planner spanning both repositories. Verified 165 API tests with native PostgreSQL/PostGIS and one live Redis skip, 10 frontend unit tests and 13 Chromium tests. Migration, readiness, Compose configuration and the web build passed. See the [session report](docs/sessions/SESSION_04.md) for commits and test details and the [handoff](docs/HANDOFF.md) for Session 5.

## Hiking companion · Session 5 · December 27, 2026

Completed the scheduled sequence with accessible list and map views, deferred frontend routes, account-scoped condition refresh limits, bounded provider calls, structured operational events, production build configuration, CI and a deployment runbook. Final checks passed with 170 API tests and one live Redis skip, 10 frontend unit tests and 14 Chromium tests through the compiled frontend and native NGINX. The [release report](docs/sessions/SESSION_05.md) records exact checks, commit history and remaining verification gaps.
