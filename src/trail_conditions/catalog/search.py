"""Bounded trail and summit search from the catalog."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

from trail_conditions.catalog.models import ElevationProfile, Peak, TrailRoute
from trail_conditions.catalog.schemas import Difficulty, Latitude, Longitude, PeakKind, RouteType, Slug, Source
from trail_conditions.database import get_session
from trail_conditions.models import Trail, trailhead_point
from trail_conditions.schemas import TrailRead

router = APIRouter(tags=["catalog"])
CatalogSession = Annotated[Session, Depends(get_session)]
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Area(BaseModel):
    west: Longitude | None = None
    south: Latitude | None = None
    east: Longitude | None = None
    north: Latitude | None = None

    @model_validator(mode="after")
    def ordered_bounds(self) -> "Area":
        if all(value is None for value in (self.west, self.south, self.east, self.north)):
            return self
        if self.west is None or self.south is None or self.east is None or self.north is None:
            raise ValueError("Area requires west, south, east and north")
        if self.west >= self.east or self.south >= self.north:
            raise ValueError("Area requires west < east and south < north")
        return self

    def envelope(self):
        return func.ST_MakeEnvelope(self.west, self.south, self.east, self.north, 4326)


class SearchQuery(Area):
    q: SearchText | None = None
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=10000)
    sort_order: Literal["asc", "desc"] = "asc"


class TrailFilters(BaseModel):
    q: SearchText | None = None
    region: SearchText | None = None
    min_distance_km: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    max_distance_km: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    min_elevation_gain_m: int | None = Field(default=None, ge=0)
    max_elevation_gain_m: int | None = Field(default=None, ge=0)
    difficulty: Difficulty | None = None
    route_type: RouteType | None = None

    @model_validator(mode="after")
    def increasing_bounds(self) -> "TrailFilters":
        for lower, upper in ((self.min_distance_km, self.max_distance_km),
                             (self.min_elevation_gain_m, self.max_elevation_gain_m)):
            if lower is not None and upper is not None and lower > upper:
                raise ValueError("Minimum filter value exceeds maximum")
        return self


class TrailSearchQuery(SearchQuery, TrailFilters):
    sort_by: Literal["name", "distance", "elevation_gain", "slug"] = "name"


class PeakSearchQuery(SearchQuery):
    kind: PeakKind | None = None
    sort_by: Literal["name", "elevation", "slug"] = "name"


class TrailSearchRead(TrailRead):
    difficulty_estimated: bool = False
    has_route: bool
    has_elevation_profile: bool
    route_type: RouteType | None
    difficulty: Difficulty | None


class PeakRead(BaseModel):
    slug: Slug
    name: str
    kind: PeakKind
    longitude: Longitude
    latitude: Latitude
    elevation_m: float | None
    provenance: Source


class Page[Row](BaseModel):
    items: list[Row]
    limit: int
    offset: int
    total: int


def trail_filters(query: TrailFilters):
    filters = []
    if query.q is not None:
        filters.append(Trail.name.icontains(query.q, autoescape=True))
    if query.region is not None:
        filters.append(func.lower(Trail.region) == query.region.lower())
    for column, lower, upper in (
        (Trail.distance_km, query.min_distance_km, query.max_distance_km),
        (Trail.elevation_gain_m, query.min_elevation_gain_m, query.max_elevation_gain_m),
    ):
        if lower is not None:
            filters.append(column >= lower)
        if upper is not None:
            filters.append(column <= upper)
    if query.difficulty is not None:
        filters.append(func.coalesce(TrailRoute.difficulty, Trail.estimated_difficulty) == query.difficulty)
    if query.route_type is not None:
        filters.append(TrailRoute.route_type == query.route_type)
    return filters


@router.get("/trails/search")
def search_trails(session: CatalogSession, query: Annotated[TrailSearchQuery, Query()]) -> Page[TrailSearchRead]:
    filters = trail_filters(query)
    if query.west is not None:
        filters.append(trailhead_point(Trail.longitude, Trail.latitude).bool_op("&&")(query.envelope()))
    matched = (select(Trail.slug).outerjoin(TrailRoute).where(*filters)).subquery()
    total = session.scalar(select(func.count()).select_from(matched))
    column = {
        "name": func.lower(Trail.name), "distance": Trail.distance_km,
        "elevation_gain": Trail.elevation_gain_m, "slug": Trail.slug,
    }[query.sort_by]
    order = column.asc() if query.sort_order == "asc" else column.desc()
    statement = (
        select(Trail, TrailRoute.route_type, TrailRoute.difficulty, ElevationProfile.trail_slug.is_not(None))
        .join(matched, matched.c.slug == Trail.slug).outerjoin(TrailRoute)
        .outerjoin(ElevationProfile, TrailRoute.trail_slug == ElevationProfile.trail_slug)
        .order_by(order, Trail.slug).offset(query.offset).limit(query.limit)
    )
    return Page[TrailSearchRead](
        items=[
            TrailSearchRead(
                **TrailRead.model_validate(trail).model_dump(), route_type=kind,
                difficulty=difficulty or trail.estimated_difficulty, difficulty_estimated=difficulty is None,
                has_route=kind is not None, has_elevation_profile=has_profile,
            )
            for trail, kind, difficulty, has_profile in session.execute(statement)
        ],
        limit=query.limit, offset=query.offset, total=total or 0,
    )


@router.get("/peaks/search")
def search_peaks(session: CatalogSession, query: Annotated[PeakSearchQuery, Query()]) -> Page[PeakRead]:
    filters = []
    if query.q is not None:
        filters.append(Peak.name.icontains(query.q, autoescape=True))
    if query.kind is not None:
        filters.append(Peak.kind == query.kind)
    if query.west is not None:
        filters.append(Peak.geometry.bool_op("&&")(query.envelope()))
    total = session.scalar(select(func.count()).select_from(Peak).where(*filters))
    column = {"name": func.lower(Peak.name), "elevation": Peak.elevation_m, "slug": Peak.slug}[query.sort_by]
    order = column.asc() if query.sort_order == "asc" else column.desc()
    statement = (
        select(Peak, func.ST_X(Peak.geometry), func.ST_Y(Peak.geometry)).options(defer(Peak.geometry)).where(*filters)
        .order_by(order.nulls_last(), Peak.slug).offset(query.offset).limit(query.limit)
    )
    return Page[PeakRead](
        items=[
            PeakRead(
                slug=peak.slug, name=peak.name, kind=peak.kind, elevation_m=peak.elevation_m,
                longitude=lon, latitude=lat, provenance=Source.model_validate(peak),
            )
            for peak, lon, lat in session.execute(statement)
        ],
        limit=query.limit, offset=query.offset, total=total or 0,
    )
