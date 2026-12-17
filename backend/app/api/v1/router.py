"""
HospitalOps AI API v1 — aggregate router.

All v1 endpoint routers are registered here.
This router is mounted at the api_prefix defined in Settings (default: /api/v1).
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    admissions,
    agents,
    analytics,
    auth,
    beds,
    events,
    forecast,
    health,
    investigations,
    jobs,
    knowledge,
    live,
    multi_agent,
    operational_forecast,
    optimization,
    patients,
    resources,
    rules,
    simulations,
    users,
)

v1_router = APIRouter()

v1_router.include_router(
    health.router,
    prefix="/health",
    tags=["health"],
)

v1_router.include_router(
    auth.router,
    prefix="/auth",
    tags=["auth"],
)

v1_router.include_router(
    patients.router,
    prefix="/patients",
    tags=["patients"],
)

v1_router.include_router(
    admissions.router,
    prefix="/admissions",
    tags=["admissions"],
)

v1_router.include_router(
    beds.router,
    prefix="/beds",
    tags=["beds"],
)

v1_router.include_router(
    resources.router,
    prefix="/resources",
    tags=["resources"],
)

v1_router.include_router(
    simulations.router,
    prefix="/simulations",
    tags=["simulations"],
)

v1_router.include_router(
    forecast.router,
    prefix="/forecast",
    tags=["forecast"],
)

v1_router.include_router(
    optimization.router,
    prefix="/optimization",
    tags=["optimization"],
)

v1_router.include_router(
    optimization.router,
    prefix="/optimizations",
    tags=["optimization"],
)

v1_router.include_router(
    optimization.router,
    prefix="/decision",
    tags=["decision"],
)

v1_router.include_router(
    knowledge.router,
    prefix="/knowledge",
    tags=["knowledge"],
)

v1_router.include_router(
    agents.router,
    prefix="/agents",
    tags=["agents"],
)

v1_router.include_router(
    multi_agent.router,
    prefix="/agent/multi-agent",
    tags=["multi-agent"],
)

v1_router.include_router(
    multi_agent.router,
    prefix="/agents/multi-agent",
    tags=["multi-agent"],
)

v1_router.include_router(
    events.router,
    prefix="/events",
    tags=["events"],
)

v1_router.include_router(
    events.router,
    prefix="/event",
    tags=["events"],
)

v1_router.include_router(
    rules.router,
    prefix="/rules",
    tags=["rules"],
)

v1_router.include_router(
    rules.router,
    prefix="/rule",
    tags=["rules"],
)

v1_router.include_router(
    operational_forecast.router,
    prefix="/forecast/operational",
    tags=["forecast"],
)

v1_router.include_router(
    analytics.router,
    prefix="/analytics",
    tags=["analytics"],
)

v1_router.include_router(
    users.router,
    prefix="/users",
    tags=["users"],
)

v1_router.include_router(
    investigations.router,
    tags=["monitoring"],
)

v1_router.include_router(
    live.router,
    prefix="/live",
    tags=["live"],
)

v1_router.include_router(
    jobs.router,
    prefix="/jobs",
    tags=["jobs"],
)
