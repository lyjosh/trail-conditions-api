# Database schema

## Existing catalog

Revision 0001 added `trails` keyed by slug, with bounded WGS 84 trailhead coordinates, positive route distance, nonnegative gain, nullable absolute elevations, and a source URL. Revision 0002 enabled PostGIS and added the GiST index on the trailhead geography expression. The original seed contains three starter hikes. The spatial supplement in revision 0004 extends that seed.

## Accounts

Revision 0003 adds three tables. Upgrading preserves starter trail rows and their spatial index. Downgrading from 0003 drops account data.

| Table | Fields and invariants |
| --- | --- |
| users | UUID primary key, normalized unique email, password hash, optional display name, imperial or metric units, creation time and nullable email verification time. |
| user_sessions | Token digest primary key, cascading user foreign key, creation and expiry timestamps with expiry after creation. Indexed by user and expiry. |
| account_tokens | Token digest primary key, cascading user foreign key, verification or reset purpose, creation and expiry timestamps with expiry after creation. Unique user and purpose pair. Indexed by expiry. |

## Spatial catalog

Revision 0004 retains the original trailhead latitude and longitude and adds a GiST index over their WGS 84 point expression for viewport queries. The existing geography expression index continues to serve radius queries.

| Table | Geometry and ownership |
| --- | --- |
| trail_routes | One WGS 84 LineString per canonical trail slug. Records route type, optional difficulty, measured length and provenance. |
| peaks | WGS 84 point for a named summit or viewpoint. Records optional elevation and source metadata. |
| trail_elevation_profiles | Ordered distance and elevation samples plus calculated statistics and source metadata. References a route and cascades on deletion. |

Route and peak geometry use GiST indexes. Each record stores its source name, stable ID, URL, license and retrieval timestamp. Raw or unreviewed segments stay outside the live catalog.

## Trip planning

Revision 0005 adds private trips and their checklist items. Each trip references an account and a canonical trail slug. Removing an account cascades to its trips and equipment. A trail referenced by a saved trip is protected from deletion. Plans store an optional Pacific calendar date and wall-clock time, walking pace, notes, and a UTC completion timestamp. A start time requires a planned date. Checklist items carry an equipment category, quantity, and packed state.


| Table | Indexes and invariants |
| --- | --- |
| `trips` | UUID primary key, owner/date and trail slug indexes. Pace defaults to 4 km/h and stays within 1–8 km/h. Notes are limited to 5,000 characters. |
| `trip_checklist_items` | UUID primary key and trip index. Deleting the trip removes its items. Labels are nonblank, quantities range from 1 to 999, and categories are constrained to the eight supported values. |

The API serializes equipment writes with a lock on the parent trip and caps the number of checklist items at 200. Downgrade from `0005` to `0004` drops both tables. Take a backup before a downgrade or incompatible migration.
