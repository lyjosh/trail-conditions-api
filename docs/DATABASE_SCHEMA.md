# Database schema

## Existing catalog

Revision 0001 added `trails` keyed by slug, with bounded WGS 84 trailhead coordinates, positive route distance, nonnegative gain, nullable absolute elevations, and a source URL. Revision 0002 enabled PostGIS and added the GiST index on the trailhead geography expression. The catalog has three starter trails and awaits verified route geometry, peaks and elevation samples.

## Accounts

Revision 0003 adds three tables. Upgrading preserves starter trail rows and their spatial index. Downgrading from 0003 drops account data.

| Table | Fields and invariants |
| --- | --- |
| users | UUID primary key, normalized unique email, password hash, optional display name, imperial or metric units, creation time and nullable email verification time. |
| user_sessions | Token digest primary key, cascading user foreign key, creation and expiry timestamps with expiry after creation. Indexed by user and expiry. |
| account_tokens | Token digest primary key, cascading user foreign key, verification or reset purpose, creation and expiry timestamps with expiry after creation. Unique user and purpose pair. Indexed by expiry. |
