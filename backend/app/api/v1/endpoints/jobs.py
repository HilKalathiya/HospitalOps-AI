"""
HospitalOps AI — background jobs API (/api/v1/jobs).

POST /jobs/simulation and /jobs/optimization take the same body as
/simulations/run and /optimization/solve, return 202 with a job id at once,
and the work runs on the worker (or in the background without Redis).
GET /jobs/{job_id} returns its status and, when done, the id of the stored
simulation or optimization run. A `job.finished` event goes out on the live
WebSocket feed when it completes.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.encoders import jsonable_encoder

from app.api.dependencies import get_current_user, require_permission
from app.core.security import get_permissions_for_role
from app.database.client import get_database
from app.database.redis_client import get_redis
from app.models.optimization import OptimizationRequest
from app.models.simulation import SimulationRequest
from app.models.user import Role, UserDocument
from app.services import jobs

router = APIRouter()

Db = Annotated[Any, Depends(get_database)]
Redis = Annotated[Any, Depends(get_redis)]


@router.post(
    "/simulation", status_code=status.HTTP_202_ACCEPTED, summary="Queue a what-if simulation"
)
async def queue_simulation(
    request: SimulationRequest,
    user: Annotated[UserDocument, Depends(require_permission("simulation.run"))],
    db: Db,
    redis: Redis,
) -> Any:
    job = await jobs.enqueue(db, redis, "simulation", request.model_dump(mode="json"), user)
    return jsonable_encoder(jobs.public(job))


@router.post(
    "/optimization", status_code=status.HTTP_202_ACCEPTED, summary="Queue an optimizer solve"
)
async def queue_optimization(
    request: OptimizationRequest,
    user: Annotated[UserDocument, Depends(require_permission("optimization.run"))],
    db: Db,
    redis: Redis,
) -> Any:
    job = await jobs.enqueue(db, redis, "optimization", request.model_dump(mode="json"), user)
    return jsonable_encoder(jobs.public(job))


@router.get("/{job_id}", summary="Status of a background job")
async def get_job(
    job_id: str, user: Annotated[UserDocument, Depends(get_current_user)], db: Db
) -> Any:
    job = await jobs.get(db, job_id)
    # Someone else's job looks the same as a missing one (no id probing).
    if job is None or (job["user_id"] != user.user_id and user.role != Role.ADMIN):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    read_perm = "simulation.read" if job["kind"] == "simulation" else "optimization.read"
    if read_perm not in get_permissions_for_role(user.role):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed.")
    return jsonable_encoder(jobs.public(job))
