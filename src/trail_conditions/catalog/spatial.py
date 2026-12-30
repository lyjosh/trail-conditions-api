"""Viewport markers, published routes and derived elevation profiles."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import defer

from trail_conditions.catalog.models import ElevationProfile, Peak, TrailRoute
from trail_conditions.catalog.schemas import Difficulty, ElevationSample, Latitude, Longitude, PeakKind, Position
from trail_conditions.catalog.schemas import RouteType, Slug, Source
from trail_conditions.catalog.search import Area, CatalogSession, TrailFilters, trail_filters
from trail_conditions.models import Trail, trailhead_point

router = APIRouter(prefix="/trails", tags=["catalog"])


class GeoJSONResponse(JSONResponse):
    media_type = "application/geo+json"


class Viewport(Area, TrailFilters):
    west: Longitude
    south: Latitude
    east: Longitude
    north: Latitude
    limit: int = Field(default=200, ge=1, le=300)

    mode: Literal["trails", "peaks"] | None = None


class PointGeometry(BaseModel):
    type: Literal["Point"] = "Point"
    coordinates: Position


class LineGeometry(BaseModel):
    type: Literal["LineString"] = "LineString"
    coordinates: list[Position] = Field(min_length=2)


class TrailheadProperties(BaseModel):
    kind: Literal["trailhead"] = "trailhead"
    slug: Slug
    name: str
    has_route: bool


class PeakProperties(BaseModel):
    kind: PeakKind
    slug: Slug
    name: str
    elevation_m: float | None
    provenance: Source


class PointFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: PointGeometry
    properties: Annotated[TrailheadProperties | PeakProperties, Field(discriminator="kind")]


class ViewportFeatures(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[PointFeature]
    truncated: bool


class RouteProperties(BaseModel):
    difficulty_estimated: bool = False
    trail_slug: Slug
    route_type: RouteType
    difficulty: Difficulty | None
    distance_m: float
    provenance: Source


class RouteFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: Slug
    geometry: LineGeometry
    properties: RouteProperties


class ElevationProfileRead(BaseModel):
    trail_slug: Slug
    samples: list[ElevationSample]
    distance_m: float
    gain_m: float
    loss_m: float
    min_elevation_m: float
    max_elevation_m: float
    spacing_m: float
    method: str
    provenance: Source


@router.get("/map", response_class=GeoJSONResponse)
def viewport_features(session: CatalogSession, box: Annotated[Viewport, Query()]) -> ViewportFeatures:
    envelope = box.envelope()
    head = trailhead_point(Trail.longitude, Trail.latitude)
    trails = session.execute(
        select(Trail.slug, Trail.name, Trail.longitude, Trail.latitude, TrailRoute.trail_slug.is_not(None))
        .outerjoin(TrailRoute).where(head.bool_op("&&")(envelope), *trail_filters(box))
        .order_by(Trail.slug).limit(box.limit + 1),
    ).all() if box.mode != "peaks" else []
    peak_filters = [Peak.geometry.bool_op("&&")(envelope)]
    if box.q is not None:
        peak_filters.append(Peak.name.icontains(box.q, autoescape=True))
    peaks = session.execute(
        select(Peak, func.ST_X(Peak.geometry), func.ST_Y(Peak.geometry)).options(defer(Peak.geometry))
        .where(*peak_filters).order_by(Peak.slug).limit(box.limit + 1),
    ).all() if box.mode != "trails" else []
    return ViewportFeatures(
        features=[
            PointFeature(
                id=f"trailhead:{slug}", geometry=PointGeometry(coordinates=(lon, lat)),
                properties=TrailheadProperties(slug=slug, name=name, has_route=has_route),
            )
            for slug, name, lon, lat, has_route in trails[:box.limit]
        ] + [
            PointFeature(
                id=f"{peak.kind}:{peak.slug}", geometry=PointGeometry(coordinates=(lon, lat)),
                properties=PeakProperties(
                    kind=peak.kind, slug=peak.slug, name=peak.name, elevation_m=peak.elevation_m,
                    provenance=Source.model_validate(peak),
                ),
            )
            for peak, lon, lat in peaks[:box.limit]
        ],
        truncated=len(trails) > box.limit or len(peaks) > box.limit,
    )


def missing_catalog_data(session: CatalogSession, slug: str, detail: str) -> HTTPException:
    if session.scalar(select(Trail.slug).where(Trail.slug == slug)) is None:
        return HTTPException(404, "Trail not found")
    return HTTPException(404, detail)


@router.get(
    "/{slug}/route", response_class=GeoJSONResponse,
    responses={404: {"description": "Unknown trail or route geometry unavailable"}},
)
def get_route(slug: Slug, session: CatalogSession) -> RouteFeature:
    row = session.execute(
        select(TrailRoute, func.ST_AsGeoJSON(TrailRoute.geometry)).options(defer(TrailRoute.geometry))
        .where(TrailRoute.trail_slug == slug),
    ).one_or_none()
    if row is None:
        raise missing_catalog_data(session, slug, "Route geometry unavailable")
    route, geometry = row
    return RouteFeature(
        id=slug, geometry=LineGeometry.model_validate_json(geometry),
        properties=RouteProperties(
            trail_slug=slug, route_type=route.route_type, difficulty=route.difficulty or session.get_one(Trail, slug).estimated_difficulty,
            difficulty_estimated=route.difficulty is None,
            distance_m=route.distance_m, provenance=Source.model_validate(route),
        ),
    )


@router.get(
    "/{slug}/elevation-profile",
    responses={404: {"description": "Unknown trail or elevation profile unavailable"}},
)
def get_profile(slug: Slug, session: CatalogSession) -> ElevationProfileRead:
    profile = session.get(ElevationProfile, slug)
    if profile is None:
        raise missing_catalog_data(session, slug, "Elevation profile unavailable")
    return ElevationProfileRead(
        trail_slug=slug, samples=profile.samples, distance_m=profile.samples[-1]["distance_m"],
        gain_m=profile.gain_m, loss_m=profile.loss_m, min_elevation_m=profile.min_elevation_m,
        max_elevation_m=profile.max_elevation_m, spacing_m=profile.spacing_m, method=profile.method,
        provenance=Source.model_validate(profile),
    )
