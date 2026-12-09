"""
HospitalOps AI — Monitoring, autonomous investigation and human approval
(Milestone 6, chunks 6.2 to 6.5).

Pipeline, run on demand or by the background monitor:

  1. Monitor   scan live occupancy, week-on-week admission growth and the
               department census forecast; emit findings.
  2. Forecast  census forecast for the department with the worst findings.
  3. Simulate  stress test from today's occupancy. The admission change is the
               observed week-on-week growth when it is positive, otherwise a
               stated +20% stress assumption.
  4. Optimize  MILP response plan prepared from that simulation.
  5. Recommend store the plan as a PENDING recommendation, raise an alert and
               (optionally) POST it to a webhook.

A person then approves, rejects or modifies the recommendation. Every
decision writes an immutable audit log entry. Nothing in this module changes
beds, patients or resources: an approved plan is a record of a human
decision, not an automatic action.
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId

from app.services import live_events
from app.services.analytics import AnalyticsService, risk_level
from app.services.operational_forecast import department_demand_forecasts

logger = logging.getLogger(__name__)

AGENT_ID = "monitoring_investigation_agent"
DEFAULT_STRESS_PCT = 20.0
DEDUPE_HOURS = 6
SEVERITY_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
DECISIONS = ("APPROVED", "REJECTED", "MODIFIED")


def _now() -> datetime:
    return datetime.now(tz=UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


# ── 1. Monitoring (pure functions, unit-tested) ────────────────────────────────


def occupancy_findings(departments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """HIGH at >=85% occupancy, CRITICAL at >=95% (same bands as the dashboard)."""
    out = []
    for d in departments:
        pct = d.get("occupancy_pct")
        level = risk_level(pct)
        if level in ("HIGH", "CRITICAL"):
            out.append({
                "type": "OCCUPANCY",
                "department_id": d["department_id"],
                "department_name": d["name"],
                "severity": level,
                "value": pct,
                "message": f"{d['name']} is {pct:.0f}% occupied ({d['available']} free bed{'' if d['available'] == 1 else 's'}).",
            })
    return out


def trend_findings(dept: dict[str, Any], daily: list[dict[str, Any]], min_growth_pct: float = 20.0,
                   min_extra_per_day: float = 1.0) -> list[dict[str, Any]]:
    """Admissions in the last 7 days vs the 7 days before."""
    adm = [r.get("total_admissions", 0) for r in daily]
    if len(adm) < 14:
        return []
    last, prev = sum(adm[-7:]) / 7, sum(adm[-14:-7]) / 7
    if prev <= 0:
        return []
    growth = (last - prev) / prev * 100
    if growth < min_growth_pct or (last - prev) < min_extra_per_day:
        return []
    return [{
        "type": "ADMISSION_TREND",
        "department_id": dept["department_id"],
        "department_name": dept["name"],
        "severity": "HIGH" if growth >= 40 else "MEDIUM",
        "value": round(growth, 1),
        "message": f"{dept['name']} admissions up {growth:.0f}% week on week ({prev:.1f} -> {last:.1f} per day).",
    }]


def forecast_findings(forecasts: dict[str, dict[str, Any]], dates: list[str] | None = None) -> list[dict[str, Any]]:
    """Upper end of the census forecast reaching usable capacity."""
    out = []
    for dept_id, f in forecasts.items():
        cap = f.get("capacity") or 0
        upper = f.get("upper") or []
        hit = next((i for i, u in enumerate(upper) if cap and u >= cap), None)
        if hit is None:
            continue
        when = dates[hit] if dates and hit < len(dates) else f"day {hit + 1}"
        out.append({
            "type": "FORECAST_BREACH",
            "department_id": dept_id,
            "department_name": f["name"],
            "severity": "CRITICAL" if hit <= 2 else "HIGH",
            "value": hit + 1,
            "message": f"{f['name']} could be full by {when} (upper forecast {upper[hit]:.1f} vs {cap} usable beds).",
        })
    return out


def pick_focus(findings: list[dict[str, Any]]) -> str | None:
    """Department with the most severe findings (ties: more findings, then id)."""
    score: dict[str, tuple[int, int]] = {}
    for f in findings:
        best, count = score.get(f["department_id"], (-1, 0))
        score[f["department_id"]] = (max(best, SEVERITY_RANK[f["severity"]]), count + 1)
    if not score:
        return None
    return sorted(score.items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0]))[0][0]


def surge_assumption(dept_findings: list[dict[str, Any]]) -> tuple[float, str]:
    trend = next((f for f in dept_findings if f["type"] == "ADMISSION_TREND"), None)
    if trend:
        pct = float(min(100.0, round(trend["value"])))
        return pct, f"admissions +{pct:.0f}% (the observed week-on-week growth continues)"
    return DEFAULT_STRESS_PCT, f"admissions +{DEFAULT_STRESS_PCT:.0f}% (standard stress test; no growth trend observed)"


# ── Service ────────────────────────────────────────────────────────────────────


_BINDING = re.compile(r"Resource Inventory for '([^']+)' fully utilized at Step (\d+)")


def summarize_solver_notes(notes: list[str], limit: int = 4) -> list[str]:
    """Collapse the solver's per-step 'binding limit' lines into one line per resource."""
    binding: dict[str, list[int]] = {}
    out: list[str] = []
    for n in notes:
        m = _BINDING.search(n)
        if m:
            binding.setdefault(m.group(1), []).append(int(m.group(2)))
        elif not n.lower().startswith("optimal allocation"):
            out.append(n)
    for res, steps in binding.items():
        out.append(f"Binding limit: {res} is fully used on {len(steps)} of the planned days; more of it would allow more surge beds.")
    return out[:limit]


class InvestigationService:
    def __init__(self, db: Any, webhook_url: str | None = None) -> None:
        self.db = db
        self.analytics = AnalyticsService(db)
        self.webhook_url = webhook_url

    # Services built straight from the database so the background loop needs no request context.
    def _simulation_service(self) -> Any:
        from app.repositories.admissions import AdmissionsRepository
        from app.repositories.audit_logs import AuditLogsRepository
        from app.repositories.beds import BedsRepository
        from app.repositories.resources import ResourcesRepository
        from app.repositories.simulations import SimulationsRepository
        from app.services.simulation import SimulationService

        db = self.db
        return SimulationService(SimulationsRepository(db), BedsRepository(db), ResourcesRepository(db),
                                 AdmissionsRepository(db), AuditLogsRepository(db))

    def _optimization_service(self) -> Any:
        from app.repositories.audit_logs import AuditLogsRepository
        from app.repositories.beds import BedsRepository
        from app.repositories.departments import DepartmentsRepository
        from app.repositories.optimizations import OptimizationsRepository
        from app.repositories.resources import ResourcesRepository
        from app.repositories.simulations import SimulationsRepository
        from app.services.optimization import OptimizationService

        db = self.db
        return OptimizationService(OptimizationsRepository(db), DepartmentsRepository(db), BedsRepository(db),
                                   ResourcesRepository(db), AuditLogsRepository(db), SimulationsRepository(db))

    # ── 1. Monitor ────────────────────────────────────────────────────────────

    async def scan(self) -> dict[str, Any]:
        ov = await self.analytics.overview()
        findings = occupancy_findings(ov["departments"])
        for d in ov["departments"]:
            findings += trend_findings(d, await self.analytics.department_daily(d["department_id"], days=14))
        forecasts = await department_demand_forecasts(self.analytics, 7)
        start = _now().date()
        dates = [(start + timedelta(days=i)).isoformat() for i in range(7)]
        findings += forecast_findings(forecasts, dates)
        findings.sort(key=lambda f: (-SEVERITY_RANK[f["severity"]], f["department_id"]))
        return {"as_of": ov["as_of"], "overall_risk": ov["overall_risk"], "findings": findings,
                "focus_department": pick_focus(findings)}

    # ── 2-5. Investigate ──────────────────────────────────────────────────────

    async def investigate(self, actor: Any, department_id: str | None = None, trigger: str = "manual") -> dict[str, Any]:
        """Run the full pipeline. Returns {'status': 'created'|'existing'|'no_findings', ...}."""
        from app.models.optimization import OptimizationRequest
        from app.models.simulation import ScenarioType, SimulationParameters, SimulationRequest

        scan = await self.scan()
        focus = department_id or scan["focus_department"]
        if not focus:
            return {"status": "no_findings", "scan": scan}

        existing = await self.db["recommendations"].find_one(
            {"department_id": focus, "status": "PENDING", "created_at": {"$gte": _now() - timedelta(hours=DEDUPE_HOURS)}},
            {"_id": 0},
        )
        if existing:
            return {"status": "existing", "recommendation": existing}

        ov_dept = next((d for d in (await self.analytics.overview())["departments"] if d["department_id"] == focus), None)
        if ov_dept is None:
            raise ValueError(f"Unknown department '{focus}'.")
        dept_findings = [f for f in scan["findings"] if f["department_id"] == focus]
        steps: list[str] = []
        tools: list[str] = ["monitor_scan"]
        steps.append(
            f"Monitor, {len(dept_findings)} finding{'' if len(dept_findings) == 1 else 's'} for {ov_dept['name']}: "
            + ("; ".join(f["message"].rstrip(".") for f in dept_findings) if dept_findings else "none, investigated on request")
        )

        # 2. Forecast
        forecasts = await department_demand_forecasts(self.analytics, 7)
        fc = forecasts.get(focus)
        forecast_ev = None
        if fc:
            tools.append("department_forecast")
            peak = max(fc["point"])
            forecast_ev = {"model": fc["model"], "capacity": fc["capacity"], "current": fc["current"],
                           "point": fc["point"], "upper": fc["upper"], "backtest_mae": fc["backtest_mae"]}
            steps.append(
                f"Forecast ({fc['model']}, backtest MAE {fc['backtest_mae']:.2f} beds): census peaks at {peak:.1f} "
                f"of {fc['capacity']} usable beds in 7 days; upper range peaks at {max(fc['upper']):.1f}."
            )

        # 3. Simulate
        pct, assumption = surge_assumption(dept_findings)
        sim_service = self._simulation_service()
        sim = await sim_service.run_simulation(
            SimulationRequest(
                scenario_name=f"Investigation: {ov_dept['name']} {assumption.split(' (')[0]}",
                parameters=SimulationParameters(scenario_type=ScenarioType.ADMISSION_SURGE, horizon_days=7,
                                                department_id=focus, admission_surge_pct=pct),
            ),
            actor,
        )
        tools.append("simulation")
        o = sim.outcome
        steps.append(
            f"Simulation, if {assumption}: peak occupancy {o.peak_occupancy_pct:.0f}%, "
            + (f"first full on {o.first_breach_date}, " if o.first_breach_date else "never full, ")
            + f"{o.days_in_shortage} days short, {o.total_unmet_admissions:.1f} patients not admitted."
        )

        # 4. Optimize
        opt_service = self._optimization_service()
        preview = await opt_service.prepare_optimization_from_simulation(sim.simulation_id)
        run = await opt_service.run_optimization(
            OptimizationRequest(plan_name=preview.suggested_plan_name[:200], parameters=preview.parameters), actor
        )
        cmp = await opt_service.compare_simulation_and_optimization(sim.simulation_id, run.run_id)
        tools.append("optimization")
        steps.append(f"Optimizer ({run.result.status}): {cmp.decision_summary}")

        surge_by_dept: dict[str, int] = {}
        for period in run.result.allocations:
            for a in period.department_allocations:
                if a.surge_beds_activated:
                    surge_by_dept[a.department_name] = surge_by_dept.get(a.department_name, 0) + int(a.surge_beds_activated)
        actions = [f"Open surge capacity in {name}: {n} bed-days over the next 7 days." for name, n in
                   sorted(surge_by_dept.items(), key=lambda kv: -kv[1])]
        actions += summarize_solver_notes(run.result.recommendations)

        severity = max((f["severity"] for f in dept_findings), key=lambda s: SEVERITY_RANK[s], default="MEDIUM")
        now = _now()
        rec_id = f"REC-{uuid.uuid4().hex[:8].upper()}"
        rec = {
            "recommendation_id": rec_id,
            "status": "PENDING",
            "agent_id": AGENT_ID,
            "trigger": trigger,
            "department_id": focus,
            "department_name": ov_dept["name"],
            "severity": severity,
            "title": f"{ov_dept['name']}: prepare for rising demand",
            "summary": (
                f"{ov_dept['name']} is {ov_dept['occupancy_pct']:.0f}% occupied. If {assumption}, occupancy peaks at "
                f"{o.peak_occupancy_pct:.0f}% and {o.total_unmet_admissions:.1f} patients could not be admitted over 7 days. "
                f"The plan below removes that shortfall in the model."
                if o.total_unmet_admissions > 0
                else f"{ov_dept['name']} is {ov_dept['occupancy_pct']:.0f}% occupied. Under the stress test ({assumption}) "
                     f"it stays within capacity (peak {o.peak_occupancy_pct:.0f}%); keep monitoring."
            ),
            "findings": dept_findings,
            "reasoning": steps,
            "tools_used": tools,
            "assumption": assumption,
            "actions": actions,
            "evidence": {
                "forecast": forecast_ev,
                "simulation": {"simulation_id": sim.simulation_id, "peak_occupancy_pct": o.peak_occupancy_pct,
                               "first_breach_date": o.first_breach_date, "days_in_shortage": o.days_in_shortage,
                               "unmet_admissions": o.total_unmet_admissions, "peak_bed_deficit": o.peak_bed_deficit},
                "optimization": {"run_id": run.run_id, "status": str(run.result.status),
                                 "surge_beds_activated": cmp.surge_beds_activated,
                                 "metrics": [m.model_dump() for m in cmp.metrics]},
            },
            "decision": None,
            "created_at": now,
            "updated_at": now,
        }
        await self.db["recommendations"].insert_one(dict(rec))
        await self._raise_alert(rec)
        return {"status": "created", "recommendation": rec}

    # ── 5. Alerts ─────────────────────────────────────────────────────────────

    async def _raise_alert(self, rec: dict[str, Any]) -> None:
        alert_type = "ICU_CAPACITY" if rec["department_id"] == "ICU" else (
            "SURGE_RISK" if any(f["type"] == "ADMISSION_TREND" for f in rec["findings"]) else "BED_SHORTAGE")
        alert = {
            "_id": str(ObjectId()),
            "alert_id": f"ALT-{uuid.uuid4().hex[:8].upper()}",
            "alert_type": alert_type,
            "severity": rec["severity"],
            "title": rec["title"][:300],
            "message": rec["summary"][:2000],
            "department_id": rec["department_id"],
            "source": f"investigation:{rec['recommendation_id']}",
            "status": "OPEN",
            "triggered_at": rec["created_at"],
            "resolved_at": None,
            "metadata": {"recommendation_id": rec["recommendation_id"]},
            "created_at": rec["created_at"],
            "updated_at": rec["created_at"],
        }
        await self.db["alerts"].insert_one(alert)
        live_events.publish("recommendation.created", recommendation_id=rec["recommendation_id"],
                            alert_id=alert["alert_id"], severity=alert["severity"], title=alert["title"],
                            department_id=alert["department_id"])
        if self.webhook_url:
            asyncio.create_task(self._post_webhook(alert))

    async def _post_webhook(self, alert: dict[str, Any]) -> None:
        import httpx

        payload = {k: (_iso(v) if isinstance(v, datetime) else v) for k, v in alert.items() if k != "_id"}
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(self.webhook_url, json={"text": f"[{alert['severity']}] {alert['title']}: {alert['message']}",
                                                          "alert": payload})
        except Exception as exc:  # best effort: never break the pipeline on a notification failure
            logger.warning("Alert webhook failed: %s", exc)

    # ── 4. Human approval ─────────────────────────────────────────────────────

    async def decide(self, recommendation_id: str, decision: str, reason: str, actor: Any,
                     modified_actions: list[str] | None = None) -> dict[str, Any]:
        decision = decision.upper()
        if decision not in DECISIONS:
            raise ValueError(f"Decision must be one of {', '.join(DECISIONS)}.")
        if len((reason or "").strip()) < 3:
            raise ValueError("A reason is required.")
        if decision == "MODIFIED" and not modified_actions:
            raise ValueError("A modified decision needs the changed actions.")
        rec = await self.db["recommendations"].find_one({"recommendation_id": recommendation_id}, {"_id": 0})
        if rec is None:
            raise LookupError("Recommendation not found.")
        if rec["status"] != "PENDING":
            raise ValueError(f"Recommendation is already {rec['status'].lower()}.")

        now = _now()
        record = {"decision": decision, "reason": reason.strip(), "by_user_id": actor.user_id, "by_name": actor.name,
                  "at": now, "modified_actions": modified_actions if decision == "MODIFIED" else None}
        res = await self.db["recommendations"].update_one(
            {"recommendation_id": recommendation_id, "status": "PENDING"},
            {"$set": {"status": decision, "decision": record, "updated_at": now}},
        )
        if res.modified_count != 1:  # someone else decided in between
            raise ValueError("Recommendation was decided by someone else.")

        await self.db["audit_logs"].insert_one({
            "_id": str(ObjectId()),
            "audit_id": f"AUD-{uuid.uuid4().hex[:10].upper()}",
            "actor_type": "USER",
            "actor_id": actor.user_id,
            "action": f"RECOMMENDATION_{decision}",
            "entity_type": "recommendation",
            "entity_id": recommendation_id,
            "details": {
                "agent_id": rec["agent_id"],
                "agent_decision": rec["summary"],
                "reason": record["reason"],
                "tools_used": rec["tools_used"],
                "recommendation": rec["actions"],
                "human_decision": decision,
                "modified_actions": record["modified_actions"],
                "decided_by": actor.name,
            },
            "timestamp": now,
            "created_at": now,
            "updated_at": now,
        })
        await self.db["alerts"].update_many(
            {"metadata.recommendation_id": recommendation_id, "status": {"$in": ["OPEN", "ACKNOWLEDGED"]}},
            {"$set": {"status": "RESOLVED", "resolved_at": now, "updated_at": now}},
        )
        rec.update(status=decision, decision=record, updated_at=now)
        live_events.publish("recommendation.decided", recommendation_id=recommendation_id, decision=decision,
                            by=actor.name)
        return rec

    async def audit_trail(self, recommendation_id: str) -> list[dict[str, Any]]:
        cur = self.db["audit_logs"].find({"entity_type": "recommendation", "entity_id": recommendation_id},
                                         {"_id": 0}).sort("timestamp", 1)
        return [d async for d in cur]


# ── Background monitor ────────────────────────────────────────────────────────


async def monitoring_loop(db: Any, interval_minutes: float, webhook_url: str | None = None) -> None:
    """Scan and investigate every `interval_minutes`. Cancelled on shutdown."""
    from app.models.user import Role, UserDocument

    actor = UserDocument(user_id="system:monitor", email="monitor@system.local", name="Background monitor",
                         password_hash="!", role=Role.ADMIN)
    service = InvestigationService(db, webhook_url)
    while True:
        try:
            result = await service.investigate(actor, trigger="scheduled")
            logger.info("Monitoring cycle: %s", result["status"])
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Monitoring cycle failed: %s", exc)
        await asyncio.sleep(interval_minutes * 60)
