"""Central API router aggregating endpoint routers for API v1."""

from fastapi import APIRouter
from app.api.routes import datasets, entities, matches, search, analytics, integrated
from app.api.v1.endpoints import matching, taxonomy

api_router = APIRouter()

api_router.include_router(datasets.router, prefix="/datasets", tags=["Datasets"])
api_router.include_router(entities.router, prefix="/entities", tags=["Entities"])
api_router.include_router(matches.router, prefix="/matches", tags=["Matches"])
api_router.include_router(search.router, prefix="/search", tags=["Search"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["Analytics"])
api_router.include_router(integrated.router, prefix="/integrated", tags=["Integrated Insights"])

# Backward-compatible endpoints
api_router.include_router(matching.router, prefix="/matching", tags=["Matching"])
api_router.include_router(taxonomy.router, prefix="/taxonomy", tags=["Taxonomy"])
