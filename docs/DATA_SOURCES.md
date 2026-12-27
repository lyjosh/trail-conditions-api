# Data sources

The bundled catalog contains Hurricane Hill, Rattlesnake Ledge, Skyline Trail Loop and Nisqually Vista Trail. See the [starter catalog sources](../README.md#starter-catalog-sources) and [catalog input](../src/trail_conditions/data/washington_trails.json) for provenance. The starter spatial supplement adds reviewed route lines, sampled profiles and named summits. Verify licenses and record attribution before importing additional data.

The [existing provider documentation](../README.md#weather-elevation-and-snowpack-sources) describes NWS, USGS 3DEP and USDA NRCS. NPS road status applies to mapped vehicle approaches. Provider outages and unsupported areas remain explicit in the data model.

## Reviewed catalog imports

Use `python -m trail_conditions.ingest import reviewed.json --dry-run` with a migrated PostgreSQL database. Dry runs validate database writes in a transaction and roll back. Remove the flag to persist the import. The input object has optional `trails`, `routes` and `peaks` lists. Trails use the existing catalog fields. Each route needs a canonical `trail_slug`, `route_type`, optional `difficulty`, ordered WGS 84 longitude/latitude pairs, and `provenance`. Each peak needs a `slug`, `name`, point `coordinates`, optional `kind` and `elevation_m`, and `provenance`. Provenance includes `source`, `source_id`, `source_url`, `license` and a timezone-aware `retrieved_at`.

Imports preserve existing trail metadata. Route and peak updates require a matching source and source ID. Changing route coordinates invalidates the derived elevation profile.

Install the optional adapters with `python -m pip install -e ".[geo]"`. The `vector input output` command accepts GeoJSON, Shapefile and GeoPackage. Use `--layer` for a GeoPackage layer and `--crs` for files with missing or incorrect CRS metadata. The USFS adapter recognizes `TRAIL_CN` and `TRAIL_NAME`. The USGS adapter reads spatial GNIS-style exports with `FEATURE_ID`, `FEATURE_NAME`, `FEATURE_CLASS` and optional `ELEV_IN_M`. Use `--id-field` and `--name-field` for source-specific variants. The `gpx input output` command preserves segment boundaries and is for tracks or waypoint routes you have permission to use. Extraction writes candidates to a separate GeoJSON file. Both commands require source, source ID prefix, URL, license and retrieval time. [USFS Washington trail metadata](https://services1.arcgis.com/IAQQkLXctKHrf8Av/ArcGIS/rest/services/USFS_Trails_WA/FeatureServer/layers) · [USGS National Map](https://www.usgs.gov/programs/national-geospatial-program/national-map)

Download a Washington OSM PBF separately if you need ODbL data. Then run `python -m trail_conditions.ingest osm washington.osm.pbf osm-candidates.geojson --retrieved-at <ISO-8601 timestamp>`. The adapter exports hiking and foot relation candidates, path segments, and mapped point features with OSM IDs and license. Incomplete or nested relations are flagged for review. Keep the ODbL extract and its derivatives separate from other source exports and display OpenStreetMap attribution when using those features. No PBF is downloaded at application startup. [Geofabrik Washington extract](https://download.geofabrik.de/north-america/us/washington.html) · [OSMF attribution guidelines](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines)

Review source points and segment IDs before assembling a hike. The `assemble` command accepts a candidate GeoJSON file, an output catalog JSON path, a trail slug, the reviewed starting longitude and latitude, a route type, and a `--member` argument for each selected source ID. The first listed segment establishes direction. Remaining selected segments can be unordered. The command rejects gaps beyond the configured tolerance, branching, detectable overlaps, and incomplete loops. It reports distance on the WGS 84 ellipsoid and the largest endpoint snap. Out-and-back geometry includes the reverse of the selected outbound line. Where needed, record the selected source segments and the land-manager description used for review.

## Elevation profiles

Use `profile reviewed.json sampled.json --trail-slug <slug> --dem <local-raster> --spacing-m 30` with the DEM source arguments. Supply a georeferenced, single-band DEM with meter units, such as a USGS 3DEP GeoTIFF. The sampler includes both endpoints, interpolates positions along the route on the WGS 84 ellipsoid and samples the nearest raster cell. A three-sample median smooths interior elevations. Gain and loss sum positive and negative changes in the smoothed elevation series. Minimum and maximum use the same series. The profile records the sample spacing, method and DEM provenance. Missing coverage and NoData reject the profile so gaps cannot read as flat ground. Different DEM editions and spacing can change the reported gain. [USGS 3DEP product guide](https://www.usgs.gov/3d-elevation-program/about-3dep-products-services)

## Bundled Washington spatial supplement

The [starter spatial file](../src/trail_conditions/data/washington_spatial_starter.json) stores three curated route overlays, three 3DEP profiles, and eight GNIS summit points. RCO publishes the centerlines as WA OCIO Category 1 Public Information for informational use. Credit Washington State RCO and the contributing land managers. Treat the lines as planning overlays. For route-finding, use current land-manager maps and advisories. Source URLs, IDs, retrieval time and license or access terms accompany each record. The National Map provides the GNIS points and 3DEP elevations. Summit elevations are null because this GNIS export omits them. [RCO source and use terms](https://www.arcgis.com/home/item.html?id=a8e9bf1b77644e9bbff6996a27030f5a) · [USGS GNIS downloads](https://www.usgs.gov/us-board-on-geographic-names/download-gnis-data)

| Trail | Source members and limitations |
| --- | --- |
| Hurricane Hill | RCO features 59724, 59723, 59717, 59718 and 59719 form the outbound route. Original geometry runs to the mapped high point. Mapped round-trip length is 5.27 km. |
| Rattlesnake Ledge | RCO features 49947, 49858, 49864, 49863 and 49860 form the path from the recreation area to the ledge spur. Largest endpoint snap was 9.60 m. Mapped round-trip length is 7.06 km. |
| Nisqually Vista Trail | RCO feature 44563 has a loop and an access stem. The itinerary includes that same stem in both directions. Mapped length is 1.69 km. NPS supplies the published 1.2 mi, 200 ft gain and easy designation. |
| Skyline Trail Loop | Trailhead and published stats retained. Adjacent candidate centerlines had a gap of about 30 m. The catalog leaves route and profile unavailable pending a connected source. |

The RCO identifiers above are object IDs from the December 23, 2026 extract. Original published route distances and gain remain available alongside sampled and mapped estimates. [Skyline trail guide](https://www.nps.gov/mora/planyourvisit/skyline-trail.htm) · [Rattlesnake Lake trail descriptions](https://www.seattle.gov/utilities/protecting-our-environment/our-water-sources/cedar-river-watershed/recreation-areas-and-trails) · [Nisqually Vista hike](https://www.nps.gov/thingstodo/hike-nisqually-vista-trail.htm)


## Interactive map

The web app defaults to USGS Topo raster tiles and Mapzen Terrarium DEM, with attribution shown in the map. Catalog attribution travels with selected routes and peaks. Before changing tile providers, confirm display terms and CORS support and supply matching attribution in the public build variables. [USGS Topo](https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer) · [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)
