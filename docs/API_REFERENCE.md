# API reference

The running API publishes JSON Schema at `/openapi.json` and interactive docs at `/docs`. The baseline schema at commit `5eda83f` exposes these successful response types.

| GET path | Response and contract |
| --- | --- |
| /trails | TrailRead array with slug, name, region, trailhead latitude/longitude, distance in km, gain in m, nullable absolute elevations and source URL. Supports limit, offset, region, max_distance_km, max_elevation_gain_m, sort_by and sort_order. |
| /trails/nearby | NearbyTrailRead array. Queries latitude, longitude, radius_km and limit and adds trailhead_distance_km. |
| /trails/{slug} | TrailRead. |
| /trails/{slug}/weather | TrailWeather with as_of, station, observation and history, precipitation coverage, temperature estimates, elevation, nullable snowpack and unavailable components. |
| /trails/{slug}/forecast | TrailForecast with source, updated_at and hourly periods. An unusable upstream forecast returns 502. |
| /trails/{slug}/conditions | TrailConditions with estimated_at, data_kind, location risks, wind, overall rating, freshness and confidence. |
| /trails/{slug}/recommendations | TrailRecommendation with local daylight date, estimated duration, nullable start window, equipment, conditions and access. Optional pace_kmh. Applies to the current Pacific day. |
| /trails/{slug}/accessibility | TrailheadAccess with checked_at, status, source_status, source_url and road reports. Covers vehicular access. |
| /health | Process liveness. |
| /ready | Database and configured Redis readiness. Failure returns 503. |

Unknown trail slugs return 404. When enabled, trail rate limits return 429 and Retry-After. Preserve provider timestamps and the distinction between observed, estimated, official, and unavailable data in downstream clients.
