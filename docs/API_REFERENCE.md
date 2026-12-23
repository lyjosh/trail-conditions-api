# API reference

The running API publishes its OpenAPI document at `/openapi.json` and interactive docs at `/docs`. The public trail and operations routes are listed below.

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

## Accounts

Pass cookies with account requests and use `X-CSRF-Protection: 1` on every account write. Browser requests with an Origin header must be on the configured allowlist. Development uses a host-only `trail_session` cookie. Production uses `__Host-trail_session` over HTTPS. Both use HttpOnly and SameSite=Lax. Sessions expire after seven days by default, with no refresh on read. Login and logout can replace or clear the browser cookie. Keep responses and credentials out of persistent frontend caches.

| Method and path | Request and outcome |
| --- | --- |
| POST /auth/register | JSON `email`, `password`. Returns generic 202 for new and duplicate normalized emails. Sends a verification message for new accounts when email is enabled. |
| POST /auth/login | JSON `email`, `password`. Returns 204 with a session cookie or a generic 401 for invalid credentials. |
| GET /auth/me | Returns `id`, `email`, `display_name`, `units`, and `email_verified_at`. Requires an active session. |
| PATCH /auth/me | JSON with optional `display_name` (null clears it) and `units` (imperial or metric). Returns the updated account. Requires an active session. |
| POST /auth/logout | Returns 204 and clears the cookie. Revokes the presented session when present. |
| POST /auth/password-reset/request | JSON `email`. Returns generic 202 for valid input when delivery is configured. |
| POST /auth/password-reset/confirm | JSON `token`, `password`. Returns 204 and revokes all of the account's sessions. Sign in again with the new password. |
| POST /auth/email-verification/request | JSON `email`. Returns generic 202 for valid input when delivery is configured. |
| POST /auth/email-verification/confirm | JSON `token`. Returns 204. Sign in as the account that received the link. |

New passwords accept 15–128 characters. Email identifiers are validated, normalized and case-insensitive. Active sessions can access account settings before verification. Invalid or expired links return 400. Invalid bodies return 422 with a generic message. CSRF failures return 403. Throttled writes return 429 with Retry-After. Account writes return 503 during configured Redis failure. Email requests also return 503 when delivery is disabled.

The verification and reset links point to `/verify-email#token=…` and `/reset-password#token=…` at the configured web origin. For local backend testing, take the token from Mailpit and submit it in the JSON body of the corresponding confirmation request. Include a cookie from a login to the receiving account when confirming verification. Clear the fragment before subsequent frontend navigation and exclude account payloads and tokens from analytics. [Mailpit Docker documentation](https://mailpit.axllent.org/docs/install/docker/)

## Catalog search

`GET /trails/search` and `GET /peaks/search` accept case-insensitive literal partial-name `q` and return `{items, total, limit, offset}`. Pages default to 20 items, with a maximum of 100 and offset at most 10,000. Sort order is `asc` or `desc`, with slug as the stable tiebreaker. Empty searches return an empty items list.

Trail filters include exact case-insensitive `region`, `min_distance_km`, `max_distance_km`, `min_elevation_gain_m`, `max_elevation_gain_m`, `difficulty` and `route_type`. Sort by `name`, `distance`, `elevation_gain` or `slug`. Trail items extend TrailRead with `has_route`, `has_elevation_profile`, and nullable `route_type` and `difficulty`. Route types are `loop`, `out_and_back` and `point_to_point`. Difficulty is `easy`, `moderate` or `hard` where supported. Unknown values do not match explicit filters.

Peak search accepts `kind=peak` or `kind=viewpoint` and sorts by `name`, `elevation` or `slug`. Missing elevations sort last. Items expose slug, name, kind, longitude, latitude, nullable elevation in meters, and provenance. Both search routes share the existing per-client catalog rate limit.

## Map, route and elevation profile

- `GET /trails/map?west=-124&south=46&east=-121&north=48` returns a GeoJSON FeatureCollection of trailheads and peaks or viewpoints in the box. Bounds include the edges and require west < east and south < north. The Washington viewport endpoint expects an unsplit box that fits within WGS 84 coordinate bounds. `limit` defaults to 200 and caps at 300 per group of trailheads and peaks. `truncated=true` means at least one group had more matches. Trailhead properties include `kind=trailhead`, `slug`, `name`, `has_route`. Peak or viewpoint properties add nullable `elevation_m` and `provenance`. Feature IDs combine kind and slug.
- `GET /trails/{slug}/route` returns a GeoJSON LineString Feature with `trail_slug`, `route_type`, nullable `difficulty`, measured `distance_m`, and `provenance`. Use this for selected route geometry. It includes both legs of a mapped out-and-back and any curated shared access stem.
- `GET /trails/{slug}/elevation-profile` returns `trail_slug`, increasing `samples` of `{distance_m, elevation_m}`, `distance_m`, `gain_m`, `loss_m`, `min_elevation_m`, `max_elevation_m`, `spacing_m`, `method`, and `provenance`. These are DEM-derived estimates.

Map and route endpoints use `application/geo+json` with WGS 84 longitude before latitude. The profile uses JSON. Show the trailhead when route or profile assets are unavailable. A known trail without an asset returns 404 with `Route geometry unavailable` or `Elevation profile unavailable`. Unknown trail slugs return 404 with `Trail not found`. Canonical catalog statistics and geometry-derived statistics can differ. [GeoJSON standard](https://www.rfc-editor.org/rfc/rfc7946)
