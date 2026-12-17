"""
HospitalOps AI — background jobs for heavy work (simulations, optimizer solves).

Flow:
    API  POST /jobs/{kind}  -> job document in MongoDB (status QUEUED)
                            -> job id pushed onto a Redis list
    worker (python -m app.worker) BRPOPs the id, claims the job atomically
                            (QUEUED -> RUNNING), runs it, stores the result id
                            (SUCCEEDED) or the error (FAILED), and announces it
                            on a Redis channel that every API instance forwards
                            to its WebSocket clients.

MongoDB is the record of every job; Redis only carries ids and notifications,
so a lost Redis message never loses a job (`requeue_stale` picks it up).

Without a real Redis (local dev, single Cloud Run instance) the API runs the
job itself in a background task: same states, same endpoints, no worker.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.services import live_events

logger = logging.getLogger(__name__)

QUEUE_KEY = "hospitalops:jobs"
EVENTS_CHANNEL = "hospitalops:live"
KINDS = ("simulation", "optimization")
STALE_AFTER = timedelta(minutes=10)

_inline_tasks: set[asyncio.Task[Any]] = set()


def _now() -> datetime:
    return datetime.now(tz=UTC)


def uses_real_redis(redis: Any) -> bool:
    """The in-memory dev stand-in cannot be shared with a worker process."""
    from app.database.redis_client import InMemoryRedis

    return redis is not None and not isinstance(redis, InMemoryRedis)


def public(job: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in job.items() if k not in ("_id", "request")}


async def enqueue(
    db: Any, redis: Any, kind: str, request: dict[str, Any], user: Any
) -> dict[str, Any]:
    if kind not in KINDS:
        raise ValueError(f"Unknown job kind '{kind}'.")
    now = _now()
    job = {
        "_id": uuid.uuid4().hex,
        "job_id": f"JOB-{uuid.uuid4().hex[:10].upper()}",
        "kind": kind,
        "status": "QUEUED",
        "request": request,
        "user_id": user.user_id,
        "result_id": None,
        "error": None,
        "mode": "worker" if uses_real_redis(redis) else "inline",
        "created_at": now,
        "started_at": None,
        "finished_at": None,
    }
    await db["jobs"].insert_one(dict(job))
    if job["mode"] == "worker":
        await redis.lpush(QUEUE_KEY, job["job_id"])
    else:
        task = asyncio.create_task(run_job(db, job["job_id"]))
        _inline_tasks.add(task)
        task.add_done_callback(_inline_tasks.discard)
    return job


async def get(db: Any, job_id: str) -> dict[str, Any] | None:
    return await db["jobs"].find_one({"job_id": job_id})


async def _execute(db: Any, kind: str, request: dict[str, Any], user: Any) -> str:
    """Run the real service and return the id of the stored result."""
    from app.repositories.audit_logs import AuditLogsRepository
    from app.repositories.beds import BedsRepository
    from app.repositories.resources import ResourcesRepository
    from app.repositories.simulations import SimulationsRepository

    if kind == "simulation":
        from app.models.simulation import SimulationRequest
        from app.repositories.admissions import AdmissionsRepository
        from app.services.simulation import SimulationService

        sim = SimulationService(
            SimulationsRepository(db),
            BedsRepository(db),
            ResourcesRepository(db),
            AdmissionsRepository(db),
            AuditLogsRepository(db),
        )
        result = await sim.run_simulation(SimulationRequest.model_validate(request), user)
        return result.simulation_id

    from app.models.optimization import OptimizationRequest
    from app.repositories.departments import DepartmentsRepository
    from app.repositories.optimizations import OptimizationsRepository
    from app.services.optimization import OptimizationService

    opt = OptimizationService(
        OptimizationsRepository(db),
        DepartmentsRepository(db),
        BedsRepository(db),
        ResourcesRepository(db),
        AuditLogsRepository(db),
        SimulationsRepository(db),
    )
    result = await opt.run_optimization(OptimizationRequest.model_validate(request), user)
    return result.run_id


async def run_job(db: Any, job_id: str, redis: Any = None) -> dict[str, Any] | None:
    """Claim and run one job. Safe to call twice: only one caller wins the claim."""
    job = await db["jobs"].find_one_and_update(
        {"job_id": job_id, "status": "QUEUED"},
        {"$set": {"status": "RUNNING", "started_at": _now()}},
        return_document=True,
    )
    if job is None:
        return None
    from app.repositories.users import UserRepository

    update: dict[str, Any]
    try:
        user = await UserRepository(db).find_by_user_id(job["user_id"])
        if user is None or not user.is_active:
            raise PermissionError("The user who queued this job no longer exists or is inactive.")
        result_id = await _execute(db, job["kind"], job["request"], user)
        update = {"status": "SUCCEEDED", "result_id": result_id}
    except (ValueError, PermissionError) as exc:
        update = {"status": "FAILED", "error": str(exc)[:500]}
    except Exception as exc:  # keep the worker alive; full detail goes to the log only
        logger.exception("Job %s failed", job_id)
        update = {
            "status": "FAILED",
            "error": f"{type(exc).__name__}: the job could not be completed.",
        }
    update["finished_at"] = _now()
    await db["jobs"].update_one({"job_id": job_id}, {"$set": update})
    event = {
        "job_id": job_id,
        "kind": job["kind"],
        "status": update["status"],
        "result_id": update.get("result_id"),
    }
    if redis is not None and uses_real_redis(redis):
        await redis.publish(EVENTS_CHANNEL, json.dumps({"type": "job.finished", **event}))
    else:
        live_events.publish("job.finished", **event)
    return {**job, **update}


async def requeue_stale(db: Any, redis: Any, older_than: timedelta = STALE_AFTER) -> int:
    """Put back jobs whose worker died mid-run, and queued jobs whose id never reached Redis."""
    cutoff = _now() - older_than
    stale = (
        await db["jobs"]
        .find(
            {
                "mode": "worker",
                "$or": [
                    {"status": "RUNNING", "started_at": {"$lt": cutoff}},
                    {"status": "QUEUED", "created_at": {"$lt": cutoff}},
                ],
            },
            {"job_id": 1},
        )
        .to_list(None)
    )
    for j in stale:
        await db["jobs"].update_one(
            {"job_id": j["job_id"]}, {"$set": {"status": "QUEUED", "started_at": None}}
        )
        await redis.lpush(QUEUE_KEY, j["job_id"])
    return len(stale)


async def forward_worker_events(redis: Any) -> None:
    """API side: relay events published by workers to this instance's WebSocket clients.

    Polls with a short timeout (the shared client has a 1.5 s socket timeout) and
    resubscribes after a connection error, so a Redis blip does not end the relay.
    """
    while True:
        pubsub = redis.pubsub()
        try:
            await pubsub.subscribe(EVENTS_CHANNEL)
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message is None:
                    continue
                _relay(message.get("data"))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Worker event relay interrupted (%s); reconnecting", exc)
            await asyncio.sleep(2)
        finally:
            try:
                await pubsub.aclose()
            except Exception:  # noqa: BLE001
                pass


def _relay(data: Any) -> None:
    try:
        event = json.loads(data)
        event_type = event.pop("type")
    except (ValueError, KeyError, TypeError, AttributeError):
        return
    live_events.publish(event_type, **event)
