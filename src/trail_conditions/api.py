"""Compose public route groups without changing their paths."""

from fastapi import APIRouter

from trail_conditions.accounts.routes import router as accounts_router
from trail_conditions.catalog.search import router as search_router
from trail_conditions.catalog.spatial import router as spatial_router
from trail_conditions.conditions_routes import router as conditions_router
from trail_conditions.health import router as health_router
from trail_conditions.planning_routes import router as planning_router
from trail_conditions.trails import router as trails_router
from trail_conditions.trips.checklist import router as checklist_router
from trail_conditions.trips.conditions import router as trip_conditions_router
from trail_conditions.trips.routes import router as trips_router
from trail_conditions.weather_routes import router as weather_router

router = APIRouter()
router.include_router(search_router)
router.include_router(spatial_router)
router.include_router(trails_router)
router.include_router(weather_router)
router.include_router(conditions_router)
router.include_router(planning_router)
router.include_router(health_router)
router.include_router(accounts_router)
router.include_router(trips_router)
router.include_router(checklist_router)
router.include_router(trip_conditions_router)
