"""Sample a reviewed route from a local elevation raster in meters."""

from itertools import pairwise
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from trail_conditions.catalog.schemas import Position, Source
from trail_conditions.ingest.schemas import ProfileInput, RouteInput

METHOD = "wgs84-geodesic/nearest-cell/median-3"


def sample_positions(path: list[Position], spacing_m: float) -> list[tuple[float, Position]]:
    from pyproj import Geod

    if not 5 <= spacing_m <= 1000:
        raise ValueError("Sample spacing must be between 5 and 1000 meters")
    geod = Geod(ellps="WGS84")
    segments = [geod.inv(*start, *end) for start, end in pairwise(path)]
    cumulative = [0.0]
    for _, _, length in segments:
        cumulative.append(cumulative[-1] + length)
    total = cumulative[-1]
    steps = ceil(total / spacing_m)
    if not 1 <= steps <= 5000:
        raise ValueError("Profile requires between 2 and 5001 samples; adjust sample spacing")
    distances = [index * spacing_m for index in range(steps)] + [total]
    positions = []
    segment_index = 0
    for distance in distances[:-1]:
        while distance >= cumulative[segment_index + 1]:
            segment_index += 1
        azimuth = segments[segment_index][0]
        along_segment = distance - cumulative[segment_index]
        lon, lat, _ = geod.fwd(*path[segment_index], azimuth, along_segment)
        positions.append((distance, (lon, lat)))
    positions.append((total, path[-1]))
    return positions


def build_profile(route: RouteInput, dem: Path, spacing_m: float, source: Source) -> ProfileInput:
    from pyproj import Transformer
    from numpy.ma import is_masked
    import rasterio

    if not dem.is_file():
        raise ValueError("Select a local elevation raster")
    samples = sample_positions(route.coordinates, spacing_m)
    with rasterio.open(dem) as raster:
        if raster.crs is None:
            raise ValueError("DEM has no horizontal CRS")
        if raster.count != 1:
            raise ValueError("Use a single-band DEM in meters")
        unit = raster.units[0]
        if unit and unit.casefold() not in {"m", "meter", "meters", "metre", "metres"}:
            raise ValueError("DEM elevation units must be meters")
        projection = Transformer.from_crs("EPSG:4326", raster.crs, always_xy=True)
        positions = [projection.transform(*position) for _, position in samples]
        for x, y in positions:
            row, col = raster.index(x, y)
            if not (0 <= row < raster.height and 0 <= col < raster.width):
                raise ValueError("DEM does not cover the entire route")
        elevations = []
        for cell in raster.sample(positions, masked=True):
            value = cell[0]
            if is_masked(value):
                raise ValueError("DEM has missing or invalid elevation on the route")
            value = float(value) * raster.scales[0] + raster.offsets[0]
            if not isfinite(value) or not -1000 <= value <= 9000:
                raise ValueError("DEM has missing or invalid elevation on the route")
            elevations.append(value)
    smoothed = [elevations[0], *(median(window) for window in zip(
        elevations, elevations[1:], elevations[2:],
    )), elevations[-1]]
    return ProfileInput(
        trail_slug=route.trail_slug, spacing_m=spacing_m, method=METHOD, provenance=source,
        samples=[
            {"distance_m": distance, "elevation_m": round(elevation, 2)}
            for (distance, _), elevation in zip(samples, smoothed, strict=True)
        ],
    )
