"""Health check route."""

from fastapi import APIRouter

from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Report that the API is running")
async def read_health() -> HealthResponse:
    """Return a fixed body so callers can tell the API apart from an unreachable port."""
    return HealthResponse(status="ok")
