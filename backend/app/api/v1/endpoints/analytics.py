"""
HospitalOps AI — Operational analytics endpoints.

Read-only aggregates over the live operational collections for the
dashboard, the monitoring agent and the command center.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.dependencies import require_permission
from app.database.client import get_database
from app.models.user import UserDocument
from app.services.analytics import AnalyticsService

router = APIRouter()


def get_analytics_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_database)],  # type: ignore[type-arg]
) -> AnalyticsService:
    return AnalyticsService(db)


@router.get("/overview", summary="Current hospital status: KPIs, risk and department occupancy")
async def overview(
    _: Annotated[UserDocument, Depends(require_permission("hospital.read"))],
    service: Annotated[AnalyticsService, Depends(get_analytics_service)],
) -> dict[str, Any]:
    return await service.overview()


@router.get("/daily", summary="Daily admissions, discharges and occupancy with calendar features")
async def daily(
    _: Annotated[UserDocument, Depends(require_permission("hospital.read"))],
    service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    days: int = Query(90, ge=7, le=730),
) -> dict[str, Any]:
    rows = await service.daily(days)
    return {"days": days, "data": rows}


@router.get("/diagnosis-mix", summary="Admissions by diagnosis category")
async def diagnosis_mix(
    _: Annotated[UserDocument, Depends(require_permission("hospital.read"))],
    service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    days: int = Query(30, ge=1, le=365),
) -> dict[str, Any]:
    return {"days": days, "data": await service.diagnosis_mix(days)}
