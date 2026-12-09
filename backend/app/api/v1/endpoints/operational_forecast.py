"""
HospitalOps AI — Operational forecast endpoints (this hospital's own history).
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.dependencies import require_permission
from app.database.client import get_database
from app.models.user import UserDocument
from app.services.analytics import AnalyticsService
from app.services.operational_forecast import TARGETS, OperationalForecastService

router = APIRouter()


def get_operational_forecast_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_database)],  # type: ignore[type-arg]
) -> OperationalForecastService:
    return OperationalForecastService(AnalyticsService(db))


@router.get("", summary="Forecast admissions, emergency admissions or ICU census for this hospital")
async def operational_forecast(
    _: Annotated[UserDocument, Depends(require_permission("predictions.read"))],
    service: Annotated[OperationalForecastService, Depends(get_operational_forecast_service)],
    target: str = Query("icu_census", description=f"One of {sorted(TARGETS)}"),
    horizon: int = Query(7, ge=1, le=14),
) -> dict[str, Any]:
    try:
        return await service.forecast(target, horizon)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/summary", summary="All operational forecasts at once")
async def operational_summary(
    _: Annotated[UserDocument, Depends(require_permission("predictions.read"))],
    service: Annotated[OperationalForecastService, Depends(get_operational_forecast_service)],
    horizon: int = Query(7, ge=1, le=14),
) -> dict[str, Any]:
    try:
        return await service.summary(horizon)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
