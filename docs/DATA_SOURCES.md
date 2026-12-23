# Data sources

The bundled catalog contains Hurricane Hill, Rattlesnake Ledge and Skyline Trail Loop. See the [starter catalog sources](../README.md#starter-catalog-sources) and [catalog input](../src/trail_conditions/data/washington_trails.json) for provenance. Route lines, peak locations, and elevation profiles await Session 2. Verify licenses and record attribution before importing additional data.

The [existing provider documentation](../README.md#weather-elevation-and-snowpack-sources) describes NWS, USGS 3DEP and USDA NRCS. NPS road status applies to mapped vehicle approaches. Provider outages and unsupported areas remain explicit in the data model.

## Reviewed catalog imports

Use `python -m trail_conditions.ingest import reviewed.json --dry-run` with a migrated PostgreSQL database. Dry runs validate database writes in a transaction and roll back. Remove the flag to persist the import. The input object has optional `trails`, `routes` and `peaks` lists. Trails use the existing catalog fields. Each route needs a canonical `trail_slug`, `route_type`, optional `difficulty`, ordered WGS 84 longitude/latitude pairs, and `provenance`. Each peak needs a `slug`, `name`, point `coordinates`, optional `kind` and `elevation_m`, and `provenance`. Provenance includes `source`, `source_id`, `source_url`, `license` and a timezone-aware `retrieved_at`.

Imports preserve existing trail metadata. Route and peak updates require a matching source and source ID. Changing route coordinates invalidates the derived elevation profile.

Install the optional adapters with `python -m pip install -e ".[geo]"`. The `vector input output` command accepts GeoJSON, Shapefile and GeoPackage. Use `--layer` for a GeoPackage layer and `--crs` for files with missing or incorrect CRS metadata. The USFS adapter recognizes `TRAIL_CN` and `TRAIL_NAME`. The USGS adapter reads spatial GNIS-style exports with `FEATURE_ID`, `FEATURE_NAME`, `FEATURE_CLASS` and optional `ELEV_IN_M`. Use `--id-field` and `--name-field` for source-specific variants. The `gpx input output` command preserves segment boundaries and is for tracks or waypoint routes you have permission to use. Extraction writes candidates to a separate GeoJSON file. Both commands require source, source ID prefix, URL, license and retrieval time. [USFS Washington trail metadata](https://services1.arcgis.com/IAQQkLXctKHrf8Av/ArcGIS/rest/services/USFS_Trails_WA/FeatureServer/layers) · [USGS National Map](https://www.usgs.gov/programs/national-geospatial-program/national-map)
