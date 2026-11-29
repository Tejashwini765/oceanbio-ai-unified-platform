"""FastAPI application entry point for the OceanBio Data Platform.

Project Title:
AI-Driven Unified Data Platform for Oceanographic, Fisheries and
Molecular Biodiversity Insights (Final-Year B.Tech Project)
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import settings
from app.core.logging import setup_logger

logger = setup_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager handling startup and shutdown events."""
    logger.info("Initializing %s in [%s] mode...", settings.PROJECT_NAME, settings.ENVIRONMENT)
    logger.info("API prefix set to: %s", settings.API_V1_STR)
    try:
        from app.database.database import create_tables
        create_tables()
    except Exception as exc:
        logger.warning("Auto table initialization skipped or encountered: %s", exc)
    yield
    logger.info("Shutting down %s...", settings.PROJECT_NAME)



app = FastAPI(
    title=settings.PROJECT_NAME,
    description=(
        "Full-stack backend providing unified ingestion and resolution for "
        "oceanographic, fisheries catch, and molecular biodiversity datasets."
    ),
    version="1.0.0",
    openapi_url="/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Also expose openapi under /api/v1 for backward compatibility
@app.get(f"{settings.API_V1_STR}/openapi.json", include_in_schema=False)
async def get_v1_openapi():
    return app.openapi()


# Configure CORS Middleware for React frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routers
from app.api.routes.auth import router as auth_router
from app.api.routes.datasets import router as datasets_router
from app.api.routes.entities import router as entities_router
from app.api.routes.matches import router as matches_router
from app.api.routes.search import router as search_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.integrated import router as integrated_router

app.include_router(auth_router, prefix="/auth", tags=["Authentication"])
app.include_router(auth_router, prefix=f"{settings.API_V1_STR}/auth", tags=["Authentication"])
app.include_router(datasets_router, prefix="/datasets", tags=["Datasets"])
app.include_router(entities_router, prefix="/entities", tags=["Entities"])
app.include_router(matches_router, prefix="/matches", tags=["Matches"])
app.include_router(search_router, prefix="/search", tags=["Search"])
app.include_router(analytics_router, prefix="/analytics", tags=["Analytics"])
app.include_router(integrated_router, prefix="/integrated", tags=["Integrated Insights"])
app.include_router(api_router, prefix=settings.API_V1_STR)



@app.get("/health", tags=["Health"])
async def health():
    """Simple platform health check endpoint."""
    return {"status": "ok"}


@app.get("/", tags=["Health"])
async def root():
    """Root platform status endpoint."""
    return {
        "status": "online",
        "project": settings.PROJECT_NAME,
        "stage": "Stage 1 Foundation",
        "docs": f"{settings.API_V1_STR}/docs",
    }


@app.get(f"{settings.API_V1_STR}/health", tags=["Health"])
async def health_check():
    """Health check endpoint for frontend and monitoring probes."""
    return {
        "status": "healthy",
        "environment": settings.ENVIRONMENT,
        "database": "postgresql",
    }

