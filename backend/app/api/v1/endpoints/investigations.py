"""
HospitalOps AI — Monitoring, investigations, recommendations and alerts.

The pipeline is: monitor scan → forecast → what-if simulation → bed
optimization → recommendation waiting for a human decision. Nothing is
applied automatically. Every approve / reject / modify decision is
written to the audit log with the agent's reasoning and the person's
reason.
"""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.encoders import jsonable_encoder
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.api.dependencies import require_permission
from app.core.config import get_settings
from app.database.client import get_database
from app.models.user import UserDocument
from app.services import live_events
from app.services.investigation import InvestigationService

router = APIRouter()

Db = Annotated[AsyncIOMotorDatabase, Depends(get_database)]  # type: ignore[type-arg]


def _service(db: Any) -> InvestigationService:
    return InvestigationService(db, get_settings().alert_webhook_url)


class DecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED", "MODIFIED"]
    reason: str = Field(min_length=3, max_length=1000)
    modified_actions: list[str] | None = Field(default=None, max_length=20)


@router.get("/monitoring/findings", summary="Run the monitor scan and return findings")
async def monitoring_findings(
    _: Annotated[UserDocument, Depends(require_permission("alerts.read"))], db: Db
) -> Any:
    return jsonable_encoder(await _service(db).scan())


@router.post("/investigations/run", summary="Investigate now and create a recommendation")
async def run_investigation(
    user: Annotated[UserDocument, Depends(require_permission("alerts.manage"))],
    db: Db,
    department_id: Annotated[str | None, Query(max_length=32)] = None,
) -> Any:
    try:
        result = await _service(db).investigate(user, department_id=department_id, trigger="manual")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return jsonable_encoder(result)


@router.get("/recommendations", summary="List agent recommendations")
async def list_recommendations(
    _: Annotated[UserDocument, Depends(require_permission("alerts.read"))],
    db: Db,
    status_filter: Annotated[
        Literal["PENDING", "APPROVED", "REJECTED", "MODIFIED"] | None, Query(alias="status")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Any:
    q = {"status": status_filter} if status_filter else {}
    cur = db["recommendations"].find(q, {"_id": 0}).sort("created_at", -1).limit(limit)
    return jsonable_encoder([d async for d in cur])


@router.get("/recommendations/{recommendation_id}", summary="Get one recommendation")
async def get_recommendation(
    recommendation_id: str, _: Annotated[UserDocument, Depends(require_permission("alerts.read"))], db: Db
) -> Any:
    rec = await db["recommendations"].find_one({"recommendation_id": recommendation_id}, {"_id": 0})
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation not found.")
    return jsonable_encoder(rec)


@router.post("/recommendations/{recommendation_id}/decision", summary="Approve, reject or modify")
async def decide_recommendation(
    recommendation_id: str,
    body: DecisionRequest,
    user: Annotated[UserDocument, Depends(require_permission("alerts.manage"))],
    db: Db,
) -> Any:
    try:
        rec = await _service(db).decide(recommendation_id, body.decision, body.reason, user, body.modified_actions)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        code = status.HTTP_409_CONFLICT if "already" in str(exc) or "someone" in str(exc) else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return jsonable_encoder(rec)


@router.get("/recommendations/{recommendation_id}/audit", summary="Audit trail for a recommendation")
async def recommendation_audit(
    recommendation_id: str, _: Annotated[UserDocument, Depends(require_permission("audit.read"))], db: Db
) -> Any:
    return jsonable_encoder(await _service(db).audit_trail(recommendation_id))


@router.get("/alerts", summary="List alerts")
async def list_alerts(
    _: Annotated[UserDocument, Depends(require_permission("alerts.read"))],
    db: Db,
    status_filter: Annotated[
        Literal["OPEN", "ACKNOWLEDGED", "RESOLVED", "DISMISSED"] | None, Query(alias="status")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Any:
    q = {"status": status_filter} if status_filter else {}
    cur = db["alerts"].find(q, {"_id": 0}).sort("triggered_at", -1).limit(limit)
    return jsonable_encoder([d async for d in cur])


@router.post("/alerts/{alert_id}/acknowledge", summary="Acknowledge an open alert")
async def acknowledge_alert(
    alert_id: str, user: Annotated[UserDocument, Depends(require_permission("alerts.manage"))], db: Db
) -> Any:
    now = datetime.now(UTC)
    res = await db["alerts"].find_one_and_update(
        {"alert_id": alert_id, "status": "OPEN"},
        {"$set": {"status": "ACKNOWLEDGED", "updated_at": now, "metadata.acknowledged_by": user.name}},
        projection={"_id": 0},
        return_document=True,
    )
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No open alert with that id.")
    live_events.publish("alert.acknowledged", alert_id=alert_id, by=user.name)
    return jsonable_encoder(res)
