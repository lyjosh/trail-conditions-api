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

Both search endpoints accept optional `west`, `south`, `east` and `north` bounds. Supply all four coordinates together to restrict results to trailheads or peaks inside the box, including its edges.

Trail filters include exact case-insensitive `region`, `min_distance_km`, `max_distance_km`, `min_elevation_gain_m`, `max_elevation_gain_m`, `difficulty` and `route_type`. Sort by `name`, `distance`, `elevation_gain` or `slug`. Trail items extend TrailRead with `has_route`, `has_elevation_profile`, and nullable `route_type` and `difficulty`. Route types are `loop`, `out_and_back` and `point_to_point`. Difficulty is `easy`, `moderate` or `hard` where supported. Unknown values do not match explicit filters.

Peak search accepts `kind=peak` or `kind=viewpoint` and sorts by `name`, `elevation` or `slug`. Missing elevations sort last. Items expose slug, name, kind, longitude, latitude, nullable elevation in meters, and provenance. Both search routes share the existing per-client catalog rate limit.

## Map, route and elevation profile

- `GET /trails/map?west=-124&south=46&east=-121&north=48` returns a GeoJSON FeatureCollection of trailheads and peaks or viewpoints in the box. Bounds include the edges and require west < east and south < north. The Washington viewport endpoint expects an unsplit box that fits within WGS 84 coordinate bounds. `limit` defaults to 200 and caps at 300 per group of trailheads and peaks. `truncated=true` means at least one group had more matches. Trailhead properties include `kind=trailhead`, `slug`, `name`, `has_route`. Peak or viewpoint properties add nullable `elevation_m` and `provenance`. Feature IDs combine kind and slug.
- `GET /trails/{slug}/route` returns a GeoJSON LineString Feature with `trail_slug`, `route_type`, nullable `difficulty`, measured `distance_m`, and `provenance`. Use this for selected route geometry. It includes both legs of a mapped out-and-back and any curated shared access stem.
- `GET /trails/{slug}/elevation-profile` returns `trail_slug`, increasing `samples` of `{distance_m, elevation_m}`, `distance_m`, `gain_m`, `loss_m`, `min_elevation_m`, `max_elevation_m`, `spacing_m`, `method`, and `provenance`. These are DEM-derived estimates.

For map markers that match search, pass `mode=trails` or `mode=peaks`, plus the same `q` and trail filters described above. Trail filters apply only to trailheads. Omitting `mode` includes both groups.

Map and route endpoints use `application/geo+json` with WGS 84 longitude before latitude. The profile uses JSON. Show the trailhead when route or profile assets are unavailable. A known trail without an asset returns 404 with `Route geometry unavailable` or `Elevation profile unavailable`. Unknown trail slugs return 404 with `Trail not found`. Canonical catalog statistics and geometry-derived statistics can differ. [GeoJSON standard](https://www.rfc-editor.org/rfc/rfc7946)

## Private trips and equipment

Trip requests require the session cookie, and writes use the account CSRF header and origin policy. Responses use `Cache-Control: no-store`. Other users' trip and item IDs receive 404. Unauthenticated requests receive 401. Invalid inputs receive 422.

| Method and path | Request and outcome |
| --- | --- |
| POST /trips | Requires a canonical `trail_slug`. Accepts optional `planned_on`, `start_time`, `pace_kmh`, `notes` and `completed`. Returns 201 with the saved trip. |
| GET /trips | Returns an array of the owner's trip summaries with their trail and status. Supports `limit` from 1 to 100 and nonnegative `offset`. The optional `status` filter accepts upcoming, undated, past, or completed. Defaults to 50 trips. |
| GET /trips/{trip_id} | Returns the full saved trip, including notes. |
| PATCH /trips/{trip_id} | Applies the supplied plan fields and returns the updated trip. Set `completed` to true or false to complete or reopen it. |
| DELETE /trips/{trip_id} | Returns 204 and removes the trip and its checklist. |
| GET /trips/{trip_id}/checklist | Returns `items`, `total` and `packed`. Counts refer to checklist rows. |
| POST /trips/{trip_id}/checklist | Returns 201. Requires a label and category. Quantity defaults to 1 and packed defaults to false. |
| PATCH /trips/{trip_id}/checklist/{item_id} | Updates supplied item fields. |
| DELETE /trips/{trip_id}/checklist/{item_id} | Removes an item and returns 204. |
| POST /trips/{trip_id}/checklist/essentials | Adds missing template labels and returns the checklist. Existing quantities and packed states are retained. |
| GET /trips/{trip_id}/conditions | Returns date-scoped planning and forecast data alongside the current weather snapshot, estimates and vehicle access report. |

A planned date is a Pacific calendar date in YYYY-MM-DD format from 1900 through 2100. Start time is local to that date and requires a date. Ambiguous or nonexistent times at daylight-saving changes are rejected. Pace is 1–8 km/h with a 4 km/h default. Notes accept up to 5,000 characters. Clear a start time or planned date with JSON null. Clearing the date also clears a saved start time. Status describes upcoming, undated, past or completed plans.

Checklist categories are `essentials`, `clothing`, `footwear`, `food_water`, `navigation`, `emergency`, `weather` and `personal`. Labels accept up to 120 characters and quantities range from 1 to 999. Sending a write that would exceed 200 items returns 409. `TRAIL_TRIP_ESSENTIALS` can override the template with a JSON list of label, category and quantity objects. Template matching is case-insensitive.

The planning response exposes estimated moving time, astronomical daylight and a buffered window keyed to the trip date. Hourly periods are scoped to the selected Pacific date when present. Forecast status distinguishes unavailable, out of range, stale and unconfirmed data. Date-specific clothing, equipment and a conditions-informed start estimate appear only for the current Pacific date. Provider failures can leave one or more sections empty while the rest of the plan remains usable. Warning objects contain a stable code, severity and evidence type. Use the current official road report and provider timestamps for interpretation and distinguish estimates from official reports.


Trip conditions refreshes use an account-scoped rate limit when Redis is configured. Defaults are 12 refreshes per 60-second window. A limited refresh returns 429 and `Retry-After`. A configured Redis outage returns 503 for this endpoint in production. Provider timeouts leave the affected sections unavailable and preserve other completed provider results and the daylight estimate.

## Estimated difficulty

Every trail stores an automatically recalculated `estimated_difficulty` based on its full trip distance and cumulative ascent. The effort score is `distance_km + elevation_gain_m / 100`. Easy is below 8, Moderate is at least 8 and below 16, and Hard is 16 or greater. For example, 6 km with 200 m gain scores 8 and is Moderate. A 10 km hike with 600 m gain scores 16 and is Hard.

Search and route responses use the published route difficulty when present and otherwise return this estimate with `difficulty_estimated=true`. The search difficulty filter uses the same effective rating, including hikes with no route geometry. This is an application effort scale based on distance and ascent. Surface, exposure, scrambling and weather require separate consideration. Revision `0006` backfills the stored generated column for existing trails, and later inserts and changes to distance or gain recalculate it automatically.
