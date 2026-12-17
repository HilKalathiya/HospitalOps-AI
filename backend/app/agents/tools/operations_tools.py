"""
HospitalOps AI — Live hospital operations tools for the copilot.

These tools read the hospital's own live collections (beds, admissions,
resources) through the analytics and operational forecast services, so the
copilot can answer "how full is the ICU", "which unit is under pressure" or
"what if ER admissions rise 30%" with this hospital's numbers.

Every number in a tool summary comes from the database or a model fitted on
it. When there is no data the tool says so instead of inventing a value.
"""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field

from app.agents.contracts import ProvenanceCategory, ProvenanceItem, ToolCategory
from app.agents.tools.base import AgentTool, DefaultToolOutput, ToolContext, ToolResult
from app.services.analytics import AnalyticsService
from app.services.operational_forecast import OperationalForecastService

logger = logging.getLogger(__name__)

DEPARTMENT_ALIASES = {
    "icu": "ICU",
    "intensive care": "ICU",
    "er": "ER",
    "emergency": "ER",
    "a&e": "ER",
    "cardiology": "CARD",
    "cardiac": "CARD",
    "general ward": "GEN",
    "general medicine": "GEN",
    "surgery": "SURG",
    "surgical": "SURG",
    "maternity": "MAT",
    "obstetrics": "MAT",
    "pediatrics": "PED",
    "paediatrics": "PED",
    "children": "PED",
}


def resolve_department(text: str | None) -> str | None:
    """Map free text ('icu', 'Emergency', 'ER') to a department id, or None."""
    if not text:
        return None
    t = text.strip().lower()
    if t.upper() in set(DEPARTMENT_ALIASES.values()):
        return t.upper()
    return DEPARTMENT_ALIASES.get(t)


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.0f}%"


def _ok(summary: str, details: dict[str, Any], records: int, provenance: list[ProvenanceItem] | None = None) -> ToolResult:
    """Successful result whose payload matches the default output contract."""
    return ToolResult(
        success=True,
        data=DefaultToolOutput(result_summary=summary, records_count=records, details=details),
        output_summary=summary,
        provenance_items=provenance or [],
    )


class _NoInput(BaseModel):
    pass


class _DepartmentInput(BaseModel):
    department_id: str = Field(description="Department id or name, e.g. 'ICU', 'ER', 'Surgery'")


# ── Hospital status ────────────────────────────────────────────────────────────


class GetHospitalStatusTool(AgentTool):
    """Current occupancy, risk and 24-hour flow for the whole hospital and each department."""

    def __init__(self, analytics: AnalyticsService) -> None:
        self.analytics = analytics

    @property
    def name(self) -> str:
        return "get_hospital_status"

    @property
    def display_name(self) -> str:
        return "Live Hospital Status"

    @property
    def description(self) -> str:
        return (
            "Current bed occupancy and risk level for the whole hospital and every department, "
            "plus admissions, emergency admissions and discharges in the last 24 hours. "
            "Use for 'how full are we', 'which department is under pressure', 'where are free beds'."
        )

    @property
    def category(self) -> ToolCategory:
        return ToolCategory.OPERATIONS

    @property
    def input_schema(self) -> type[BaseModel]:
        return _NoInput

    @property
    def required_permission(self) -> str:
        return "hospital.read"

    @property
    def tags(self) -> list[str]:
        return ["operations", "occupancy", "beds", "status", "risk"]

    async def execute(self, arguments: BaseModel, context: ToolContext) -> ToolResult:
        ov = await self.analytics.overview()
        if not ov.get("has_data"):
            return _ok("No bed data is loaded for this hospital yet.", {}, 0)
        k = ov["kpis"]
        depts = sorted(ov["departments"], key=lambda d: d["occupancy_pct"] or 0, reverse=True)
        lines = [
            f"Hospital status as of {ov['as_of'][:16].replace('T', ' ')} UTC: overall risk {ov['overall_risk']}.",
            f"Hospital occupancy {_pct(k['hospital_occupancy_pct'])} with {k['available_beds']} free beds; "
            f"ICU {_pct(k['icu_occupancy_pct'])} with {k['icu_available_beds']} free ICU beds.",
            f"Last 24 h: {k['admissions_24h']} admissions ({k['emergency_admissions_24h']} emergency), "
            f"{k['discharges_24h']} discharges; {k['active_inpatients']} inpatients now.",
            "Departments by occupancy:",
        ]
        for d in depts:
            lines.append(
                f"- {d['name']} ({d['department_id']}): {_pct(d['occupancy_pct'])}, {d['occupied']} of "
                f"{d['total_beds'] - d['maintenance']} usable beds, {d['available']} free, risk {d['risk_level']}"
            )
        return _ok(
            "\n".join(lines),
            {"overview": ov},
            len(depts),
            [
                ProvenanceItem(
                    category=ProvenanceCategory.OBSERVED_DATA,
                    id="analytics_overview",
                    label="Live bed census (beds collection)",
                    details={"as_of": ov["as_of"], "observed": True},
                )
            ],
        )


# ── Department status ──────────────────────────────────────────────────────────


class GetDepartmentStatusTool(AgentTool):
    """Occupancy, free beds and two-week admission trend for one department."""

    def __init__(self, analytics: AnalyticsService) -> None:
        self.analytics = analytics

    @property
    def name(self) -> str:
        return "get_department_status"

    @property
    def display_name(self) -> str:
        return "Department Status"

    @property
    def description(self) -> str:
        return (
            "Live status of one department (ICU, ER, CARD, GEN, SURG, MAT, PED): occupied and free beds, "
            "beds under maintenance, risk level and admissions per day over the last 14 days."
        )

    @property
    def category(self) -> ToolCategory:
        return ToolCategory.OPERATIONS

    @property
    def input_schema(self) -> type[BaseModel]:
        return _DepartmentInput

    @property
    def required_permission(self) -> str:
        return "hospital.read"

    @property
    def tags(self) -> list[str]:
        return ["operations", "department", "icu", "beds"]

    async def execute(self, arguments: BaseModel, context: ToolContext) -> ToolResult:
        args = arguments if isinstance(arguments, _DepartmentInput) else _DepartmentInput.model_validate(arguments)
        dept_id = resolve_department(args.department_id) or args.department_id.upper()
        ov = await self.analytics.overview()
        dept = next((d for d in ov["departments"] if d["department_id"] == dept_id), None)
        if dept is None:
            known = ", ".join(d["department_id"] for d in ov["departments"]) or "none"
            return ToolResult(
                success=False,
                error_message=f"Unknown department '{args.department_id}'. Known: {known}.",
                output_summary=f"Unknown department '{args.department_id}'.",
            )
        daily = await self.analytics.department_daily(dept_id, days=14)
        adm = [r.get("total_admissions", 0) for r in daily]
        avg = sum(adm) / len(adm) if adm else None
        last7 = sum(adm[-7:]) / 7 if len(adm) >= 7 else None
        prev7 = sum(adm[-14:-7]) / 7 if len(adm) >= 14 else None
        trend = ""
        if last7 is not None and prev7:
            change = (last7 - prev7) / prev7 * 100
            trend = f" Last 7 days averaged {last7:.1f}/day vs {prev7:.1f}/day the week before ({change:+.0f}%)."
        summary = (
            f"{dept['name']} ({dept_id}): {_pct(dept['occupancy_pct'])} occupied, {dept['occupied']} of "
            f"{dept['total_beds'] - dept['maintenance']} usable beds, {dept['available']} free, "
            f"{dept['reserved']} reserved, {dept['maintenance']} in maintenance; risk {dept['risk_level']}."
            + (f" Admissions over 14 days: {avg:.1f}/day on average." if avg is not None else "")
            + trend
        )
        return _ok(
            summary,
            {"department": dept, "daily": daily},
            len(daily),
            [
                ProvenanceItem(
                    category=ProvenanceCategory.OBSERVED_DATA,
                    id=f"department_status:{dept_id}",
                    label=f"Live census for {dept['name']}",
                    details={"observed": True},
                )
            ],
        )


# ── Hospital forecast ──────────────────────────────────────────────────────────


class _ForecastInput(BaseModel):
    target: str = Field(
        default="icu_census",
        description="'icu_census' (occupied ICU beds), 'total_admissions' or 'emergency_admissions'",
    )
    horizon: int = Field(default=7, ge=1, le=14, description="Days ahead (1-14)")


class GetHospitalForecastTool(AgentTool):
    """Backtested forecast for this hospital's ICU census or admissions."""

    def __init__(self, forecasts: OperationalForecastService) -> None:
        self.forecasts = forecasts

    @property
    def name(self) -> str:
        return "get_hospital_forecast"

    @property
    def display_name(self) -> str:
        return "Hospital Forecast"

    @property
    def description(self) -> str:
        return (
            "Forecast for THIS hospital, fitted on its own admission history: ICU census (occupied ICU beds), "
            "total admissions or emergency admissions, 1-14 days ahead, with an 80% range, the model chosen "
            "by backtest and the first day the ICU could be full."
        )

    @property
    def category(self) -> ToolCategory:
        return ToolCategory.FORECASTING

    @property
    def input_schema(self) -> type[BaseModel]:
        return _ForecastInput

    @property
    def required_permission(self) -> str:
        return "predictions.read"

    @property
    def tags(self) -> list[str]:
        return ["forecast", "icu", "admissions", "hospital"]

    async def execute(self, arguments: BaseModel, context: ToolContext) -> ToolResult:
        args = arguments if isinstance(arguments, _ForecastInput) else _ForecastInput.model_validate(arguments)
        try:
            f = await self.forecasts.forecast(args.target, args.horizon)
        except ValueError as exc:
            return ToolResult(success=False, error_message=str(exc), output_summary=str(exc))
        preds = f.get("predictions") or []
        if not preds:
            return _ok("Not enough history to forecast yet.", {}, 0)
        sel = f["selection"]
        lines = [
            f"Forecast of {args.target} for the next {len(preds)} days (model {f['model']}, "
            f"backtest MAE {sel['backtest_mae']:.2f} {f['units']}"
            + (
                f", seasonal naive MAE {sel['seasonal_naive_mae']:.2f}"
                if sel.get("seasonal_naive_mae") is not None
                else ""
            )
            + "):"
        ]
        for p in preds:
            occ = f" ({p['occupancy_pct']:.0f}% of capacity)" if p.get("occupancy_pct") is not None else ""
            lines.append(f"- {p['date']}: {p['value']:.1f} (80% range {p['lower']:.1f}-{p['upper']:.1f}){occ}")
        s = f.get("summary")
        if s:
            lines.append(
                f"Peak {s['peak_census']:.1f} on {s['peak_date']} ({_pct(s['peak_occupancy_pct'])} of {f.get('capacity')} beds, "
                f"risk {s['peak_risk_level']})."
            )
            lines.append(
                f"The upper end of the range reaches full capacity on {s['first_possible_breach_date']}."
                if s.get("first_possible_breach_date")
                else "Even the upper end of the range stays below full capacity."
            )
        return _ok(
            "\n".join(lines),
            {"forecast": f},
            len(preds),
            [
                ProvenanceItem(
                    category=ProvenanceCategory.FORECAST,
                    id=f"operational_forecast:{args.target}:{args.horizon}",
                    label=f"Hospital {args.target} forecast ({f['model']})",
                    details={"origin": f.get("forecast_origin"), "backtest_mae": sel["backtest_mae"]},
                )
            ],
        )


# ── What-if scenario ───────────────────────────────────────────────────────────


class _ScenarioInput(BaseModel):
    department_id: str | None = Field(default=None, description="Department, or omit for the whole hospital")
    admission_surge_pct: float = Field(default=0.0, ge=-90, le=300, description="Change in admissions, %")
    discharge_change_pct: float = Field(default=0.0, ge=-90, le=200, description="Change in discharges, %")
    capacity_delta_beds: int = Field(default=0, ge=-200, le=200, description="Beds added (+) or closed (-)")
    horizon_days: int = Field(default=14, ge=1, le=30)


class RunWhatIfScenarioTool(AgentTool):
    """Run a capacity what-if simulation from today's real occupancy."""

    def __init__(self, simulation_service: Any) -> None:
        self.simulation_service = simulation_service

    @property
    def name(self) -> str:
        return "run_what_if_scenario"

    @property
    def display_name(self) -> str:
        return "What-if Scenario"

    @property
    def description(self) -> str:
        return (
            "Simulate the next days if admissions or discharges change or beds are added, starting from today's "
            "real occupancy and observed length of stay. Returns peak occupancy, first day full, days short of "
            "beds and patients who could not be admitted. Only saves a simulation record; changes nothing in the hospital."
        )

    @property
    def category(self) -> ToolCategory:
        return ToolCategory.SIMULATION

    @property
    def input_schema(self) -> type[BaseModel]:
        return _ScenarioInput

    @property
    def required_permission(self) -> str:
        return "simulation.run"

    @property
    def tags(self) -> list[str]:
        return ["simulation", "what-if", "surge", "capacity"]

    async def execute(self, arguments: BaseModel, context: ToolContext) -> ToolResult:
        from app.models.simulation import ScenarioType, SimulationParameters, SimulationRequest

        args = arguments if isinstance(arguments, _ScenarioInput) else _ScenarioInput.model_validate(arguments)
        dept = resolve_department(args.department_id) if args.department_id else None
        scope = dept or "whole hospital"
        name = (
            f"Copilot: {scope} admissions {args.admission_surge_pct:+.0f}%, discharges "
            f"{args.discharge_change_pct:+.0f}%, beds {args.capacity_delta_beds:+d}"
        )
        try:
            res = await self.simulation_service.run_simulation(
                SimulationRequest(
                    scenario_name=name,
                    parameters=SimulationParameters(
                        scenario_type=ScenarioType.ADMISSION_SURGE,
                        horizon_days=args.horizon_days,
                        department_id=dept,
                        admission_surge_pct=args.admission_surge_pct,
                        discharge_change_pct=args.discharge_change_pct,
                        capacity_delta_beds=args.capacity_delta_beds,
                    ),
                ),
                context.user,
            )
        except ValueError as exc:
            return ToolResult(success=False, error_message=str(exc), output_summary=str(exc))
        o = res.outcome
        b = res.baseline_summary
        summary = (
            f"Scenario '{name}' over {args.horizon_days} days, starting from {b.get('occupied_beds')} occupied of "
            f"{b.get('total_beds')} usable beds and {b.get('daily_admission_baseline', 0):.1f} admissions/day: "
            f"peak occupancy {o.peak_occupancy_pct:.0f}%, "
            + (f"first full on {o.first_breach_date}, " if o.first_breach_date else "never full, ")
            + f"{o.days_in_shortage} days short of beds, peak shortage {o.peak_bed_deficit:.1f} beds, "
            f"{o.total_unmet_admissions:.1f} patients could not be admitted. Simulation id {res.simulation_id}."
        )
        return _ok(
            summary,
            {"simulation": res.model_dump(mode="json")},
            len(o.projections),
            [
                ProvenanceItem(
                    category=ProvenanceCategory.SIMULATION,
                    id=res.simulation_id,
                    label=name,
                    details={"peak_occupancy_pct": o.peak_occupancy_pct},
                )
            ],
        )


# ── Resource inventory ─────────────────────────────────────────────────────────


class _ResourceInput(BaseModel):
    department_id: str | None = Field(default=None, description="Department, or omit for all")


class GetResourceInventoryTool(AgentTool):
    """Equipment and staffing inventory with availability."""

    def __init__(self, db: Any) -> None:
        self.db = db

    @property
    def name(self) -> str:
        return "get_resource_inventory"

    @property
    def display_name(self) -> str:
        return "Resource Inventory"

    @property
    def description(self) -> str:
        return (
            "Ventilators, monitors, staff and other resources: total, available and status per department. "
            "Use for 'how many ventilators are free', 'are we short of staff in ICU'."
        )

    @property
    def category(self) -> ToolCategory:
        return ToolCategory.OPERATIONS

    @property
    def input_schema(self) -> type[BaseModel]:
        return _ResourceInput

    @property
    def required_permission(self) -> str:
        return "resources.read"

    @property
    def tags(self) -> list[str]:
        return ["resources", "equipment", "ventilators", "staff"]

    async def execute(self, arguments: BaseModel, context: ToolContext) -> ToolResult:
        args = arguments if isinstance(arguments, _ResourceInput) else _ResourceInput.model_validate(arguments)
        query: dict[str, Any] = {}
        dept = resolve_department(args.department_id) if args.department_id else None
        if dept:
            query["department_id"] = dept
        rows = [r async for r in self.db["resources"].find(query, {"_id": 0}).sort("name", 1)]
        if not rows:
            return _ok("No resources are recorded for that scope.", {"resources": []}, 0)
        lines = [f"Resource inventory ({dept or 'all departments'}):"]
        for r in rows:
            total = r.get("quantity_total") or 0
            avail = r.get("quantity_available") or 0
            share = f"{avail / total * 100:.0f}% free" if total else "n/a"
            lines.append(
                f"- {r.get('name')} [{r.get('department_id') or 'shared'}]: {avail} of {total} {r.get('unit', 'units')} available "
                f"({share}), status {r.get('status')}"
            )
        return _ok(
            "\n".join(lines),
            {"resources": rows},
            len(rows),
            [
                ProvenanceItem(
                    category=ProvenanceCategory.OBSERVED_DATA,
                    id="resources",
                    label="Resource inventory (resources collection)",
                    details={"count": len(rows), "observed": True},
                )
            ],
        )


# ── Deterministic intent routing (used by the planner in mock/offline mode) ────

import re  # noqa: E402

LIVE_TOOL_NAMES = {
    "get_hospital_status",
    "get_department_status",
    "get_hospital_forecast",
    "run_what_if_scenario",
    "get_resource_inventory",
    "find_similar_surges",
}

_BENCHMARK_WORDS = ("benchmark", "nhsn", "hero dmc", "dataset", "national", "research")
_POLICY_WORDS = ("policy", "policies", "sop", "protocol", "guideline", "procedure", "what does our", "rule")
_FORECAST_WORDS = ("forecast", "predict", "will ", "next week", "this week", "tomorrow", "next few days",
                   "run out", "coming days", "next 7", "next 14", "expected")
_RESOURCE_WORDS = ("ventilator", "monitor", "equipment", "staff", "nurse", "resource", "dialysis", "infusion")
_STATUS_WORDS = ("how full", "occupancy", "occupied", "bed", "free", "available", "pressure", "busy",
                 "right now", "today", "status", "capacity", "crowded", "overview", "situation")
_SIMILAR = re.compile(r"(seen (this|it|that) before|similar|previous surge|past surge|last time|happened before|history)")
_WHAT_IF = re.compile(r"(what\s+(happens|if)|if\s+\w+.*(rise|rises|increase|increases|jump|jumps|surge|drop|fall)|scenario|simulate)")
_PCT = re.compile(r"([+-]?\d{1,3}(?:\.\d+)?)\s*(%|percent)")


def _find_department(text: str) -> str | None:
    t = f" {text.lower()} "
    for alias in sorted(DEPARTMENT_ALIASES, key=len, reverse=True):
        if re.search(rf"[^a-z]{re.escape(alias)}[^a-z]", t):
            return DEPARTMENT_ALIASES[alias]
    return None


def plan_operations_calls(task: str) -> list[tuple[str, dict[str, Any], str]]:
    """
    Map a plain-language operational question to live tool calls, in order.

    Returns an empty list when the question is not about live operations
    (policy questions, research benchmarks), so other planners handle it.
    """
    t = task.lower()
    if any(w in t for w in _BENCHMARK_WORDS) or any(w in t for w in _POLICY_WORDS):
        return []

    dept = _find_department(t)
    calls: list[tuple[str, dict[str, Any], str]] = []

    if _SIMILAR.search(t):
        calls.append(("get_department_status", {"department_id": dept}, f"Read live census for {dept}.")
                     if dept else ("get_hospital_status", {}, "Read live occupancy for every department."))
        calls.append(("find_similar_surges", {"department_id": dept} if dept else {},
                      "Look for earlier periods like the last week and what followed."))
        return calls

    what_if = bool(_WHAT_IF.search(t)) and bool(_PCT.search(t) or "bed" in t)
    forecast = any(w in t for w in _FORECAST_WORDS)
    resources = any(w in t for w in _RESOURCE_WORDS)
    status = any(w in t for w in _STATUS_WORDS) or dept is not None

    if not (what_if or forecast or resources or status):
        return []

    if dept:
        calls.append(("get_department_status", {"department_id": dept}, f"Read live census for {dept}."))
    else:
        calls.append(("get_hospital_status", {}, "Read live occupancy for every department."))

    if forecast and not what_if:
        if "emergency" in t or dept == "ER":
            target = "emergency_admissions"
        elif "admission" in t and dept != "ICU":
            target = "total_admissions"
        else:
            target = "icu_census"
        horizon = 14 if ("two weeks" in t or "14" in t or "fortnight" in t) else 7
        calls.append(("get_hospital_forecast", {"target": target, "horizon": horizon},
                      f"Forecast {target} for the next {horizon} days from this hospital's history."))

    if resources:
        calls.append(("get_resource_inventory", {"department_id": dept} if dept else {},
                      "Check equipment and staffing availability."))

    if what_if:
        pcts = [float(m.group(1)) for m in _PCT.finditer(t)]
        adm = pcts[0] if pcts else 0.0
        if any(w in t for w in ("drop", "fall", "decrease", "fewer")) and adm > 0:
            adm = -adm
        disch = 0.0
        if "discharg" in t:
            disch = pcts[1] if len(pcts) > 1 else (pcts[0] if pcts else 0.0)
            if any(w in t for w in ("slow", "slower", "delay", "fewer discharges")) and disch > 0:
                disch = -disch
            if len(pcts) == 1:
                adm = 0.0
        beds = 0
        m = re.search(r"(add|open|extra)\s+(\d{1,3})\s+(surge\s+)?beds?", t)
        if m:
            beds = int(m.group(2))
        horizon = 7 if ("week" in t and "two weeks" not in t) else 14
        calls.append((
            "run_what_if_scenario",
            {"department_id": dept, "admission_surge_pct": adm, "discharge_change_pct": disch,
             "capacity_delta_beds": beds, "horizon_days": horizon},
            "Simulate the scenario from today's real occupancy.",
        ))
    return calls


# ── Similar past surges ───────────────────────────────────────────────────────


class _SimilarInput(BaseModel):
    department_id: str | None = Field(default=None, description="Department id or name; omit for the whole hospital")
    window_days: int = Field(default=7, ge=3, le=21, description="Length of the recent period to match")
    horizon_days: int = Field(default=7, ge=1, le=14, description="Days after each match to report")


class FindSimilarSurgesTool(AgentTool):
    """Earlier periods whose occupancy looked like the last week, and what happened next."""

    def __init__(self, analytics: AnalyticsService, db: Any = None) -> None:
        self.analytics = analytics
        self.db = db

    @property
    def name(self) -> str:
        return "find_similar_surges"

    @property
    def display_name(self) -> str:
        return "Similar Past Surges"

    @property
    def description(self) -> str:
        return (
            "Search this hospital's own history for periods whose occupancy level and trend looked like the "
            "last week, and report what happened in the following days (peak, days at 95%+) and any "
            "recommendation raised then. Use for 'have we seen this before', 'similar previous surges'."
        )

    @property
    def category(self) -> ToolCategory:
        return ToolCategory.OPERATIONS

    @property
    def input_schema(self) -> type[BaseModel]:
        return _SimilarInput

    @property
    def required_permission(self) -> str:
        return "hospital.read"

    @property
    def tags(self) -> list[str]:
        return ["operations", "history", "surge", "analogue"]

    async def execute(self, arguments: BaseModel, context: ToolContext) -> ToolResult:
        from app.services.surge_history import (
            DayPoint,
            attach_responses,
            describe,
            find_similar_episodes,
        )

        args = arguments if isinstance(arguments, _SimilarInput) else _SimilarInput.model_validate(arguments)
        dept_id = resolve_department(args.department_id) if args.department_id else None
        if args.department_id and dept_id is None:
            dept_id = args.department_id.upper()
        history_days = 365
        if dept_id:
            rows = await self.analytics.department_daily(dept_id, days=history_days)
            if not rows:
                return ToolResult(success=False, error_message=f"Unknown department '{args.department_id}'.",
                                  output_summary=f"Unknown department '{args.department_id}'.")
            series = [DayPoint(r["date"], r["icu_occupancy_pct"], r["total_admissions"], r["emergency_admissions"])
                      for r in rows]
            label = dept_id
        else:
            rows = await self.analytics.daily(days=history_days)
            depts = await self.analytics._departments()
            capacity = sum(d.get("capacity") or 0 for d in depts)
            series = [
                DayPoint(r["date"], (r["icu_census"] + r["ward_census"]) / capacity * 100 if capacity else None,
                         r["total_admissions"], r["emergency_admissions"])
                for r in rows
            ]
            label = "The hospital"
        # Days before the first admission on record carry no information.
        first = next((i for i, p in enumerate(series) if p.admissions), len(series))
        series = series[first:]
        result = find_similar_episodes(series, window=args.window_days, horizon=args.horizon_days, k=3)
        await attach_responses(self.db, result, dept_id)
        summary = describe(result, label)
        return _ok(
            summary,
            {"similar_surges": result, "department_id": dept_id},
            len(result.get("matches", [])),
            [
                ProvenanceItem(
                    category=ProvenanceCategory.OBSERVED_DATA,
                    id=f"surge_history:{dept_id or 'hospital'}",
                    label="Daily census rebuilt from the admissions collection",
                    details={"observed": True, "days": len(series)},
                )
            ],
        )
