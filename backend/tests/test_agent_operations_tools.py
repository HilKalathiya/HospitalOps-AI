"""Live hospital operations tools for the copilot, and how the planner routes to them."""

from types import SimpleNamespace

import pytest

from app.agents.planner import AgentPlanner
from app.agents.tools.base import ToolContext
from app.agents.tools.operations_tools import (
    GetDepartmentStatusTool,
    GetHospitalForecastTool,
    GetHospitalStatusTool,
    GetResourceInventoryTool,
    RunWhatIfScenarioTool,
    plan_operations_calls,
    resolve_department,
)
from app.knowledge.generation.provider import MockLLMProvider
from app.models.user import Role, UserDocument

USER = UserDocument(user_id="u1", email="m@x.test", name="M", password_hash="h", role=Role.OPERATIONS_MANAGER)
CTX = ToolContext(user=USER, permissions=["hospital.read"], run_id="run_test")


def _dept(dept_id, name, total, occupied, available, maintenance=0, pct=None, risk="LOW"):
    return {
        "department_id": dept_id, "name": name, "department_type": "WARD", "total_beds": total,
        "occupied": occupied, "available": available, "reserved": 0, "maintenance": maintenance,
        "occupancy_pct": pct, "risk_level": risk,
    }


OVERVIEW = {
    "as_of": "2026-12-09T10:00:00+00:00",
    "has_data": True,
    "overall_risk": "HIGH",
    "kpis": {
        "active_inpatients": 120, "admissions_24h": 30, "emergency_admissions_24h": 20, "discharges_24h": 25,
        "icu_occupancy_pct": 91.3, "icu_available_beds": 2, "hospital_occupancy_pct": 80.0, "available_beds": 30,
    },
    "departments": [
        _dept("PED", "Paediatrics", 25, 10, 15, pct=40.0),
        _dept("ICU", "Intensive Care Unit", 24, 21, 2, maintenance=1, pct=91.3, risk="HIGH"),
    ],
}


class FakeAnalytics:
    async def overview(self):
        return OVERVIEW

    async def department_daily(self, department_id, days=14):
        return [{"date": f"d{i}", "total_admissions": 3 if i < 7 else 5} for i in range(14)]


class FakeForecasts:
    async def forecast(self, target, horizon=7):
        return {
            "model": "holt_winters_damped", "units": "occupied ICU beds", "capacity": 23,
            "forecast_origin": "2026-12-08",
            "selection": {"backtest_mae": 1.5, "seasonal_naive_mae": 2.0},
            "predictions": [
                {"date": "2026-12-09", "value": 21.0, "lower": 19.0, "upper": 23.4, "occupancy_pct": 91.3},
            ],
            "summary": {
                "peak_census": 21.0, "peak_date": "2026-12-09", "peak_occupancy_pct": 91.3,
                "peak_risk_level": "HIGH", "first_possible_breach_date": "2026-12-09",
            },
        }


# ── Routing ────────────────────────────────────────────────────────────────────


def test_icu_question_reads_department_then_forecast():
    calls = plan_operations_calls("How full is the ICU and will it run out of beds this week?")
    assert [c[0] for c in calls] == ["get_department_status", "get_hospital_forecast"]
    assert calls[0][1] == {"department_id": "ICU"}
    assert calls[1][1]["target"] == "icu_census"


def test_what_if_question_parses_department_and_percentage():
    calls = plan_operations_calls("What happens if emergency admissions rise 30% for two weeks?")
    sim = {c[0]: c[1] for c in calls}["run_what_if_scenario"]
    assert sim["department_id"] == "ER"
    assert sim["admission_surge_pct"] == 30.0
    assert sim["horizon_days"] == 14


def test_slower_discharges_become_negative_change():
    sim = {c[0]: c[1] for c in plan_operations_calls("What if discharges are 20% slower in surgery?")}
    assert sim["run_what_if_scenario"]["discharge_change_pct"] == -20.0
    assert sim["run_what_if_scenario"]["admission_surge_pct"] == 0.0


@pytest.mark.parametrize(
    "question",
    ["What does our policy say about opening surge beds?", "Show the NHSN benchmark leaderboard", "hello"],
)
def test_policy_benchmark_and_chit_chat_are_not_routed_to_live_tools(question):
    assert plan_operations_calls(question) == []


def test_resolve_department_aliases():
    assert resolve_department("intensive care") == "ICU"
    assert resolve_department("Emergency") == "ER"
    assert resolve_department("icu") == "ICU"
    assert resolve_department("cafeteria") is None


# ── Tools ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_hospital_status_lists_departments_by_occupancy():
    res = await GetHospitalStatusTool(FakeAnalytics()).execute(GetHospitalStatusTool(FakeAnalytics()).input_schema(), CTX)
    assert res.success
    text = res.output_summary
    assert "ICU 91%" in text and "2 free ICU beds" in text
    assert text.index("Intensive Care Unit") < text.index("Paediatrics")
    assert "21 of 23 usable beds" in text  # maintenance bed excluded
    assert str(res.provenance_items[0].category).endswith("OBSERVED_DATA")


@pytest.mark.asyncio
async def test_department_status_reports_trend_and_rejects_unknown():
    tool = GetDepartmentStatusTool(FakeAnalytics())
    ok = await tool.execute({"department_id": "intensive care"}, CTX)
    assert ok.success and "Intensive Care Unit (ICU): 91%" in ok.output_summary
    assert "5.0/day vs 3.0/day" in ok.output_summary
    bad = await tool.execute({"department_id": "cafeteria"}, CTX)
    assert not bad.success and "Unknown department" in bad.output_summary


@pytest.mark.asyncio
async def test_forecast_tool_reports_breach_and_backtest():
    res = await GetHospitalForecastTool(FakeForecasts()).execute({"target": "icu_census", "horizon": 7}, CTX)
    assert "backtest MAE 1.50" in res.output_summary
    assert "reaches full capacity on 2026-12-09" in res.output_summary


@pytest.mark.asyncio
async def test_what_if_tool_summarises_simulation_outcome():
    outcome = SimpleNamespace(
        peak_occupancy_pct=112.0, first_breach_date="2026-12-12", days_in_shortage=5,
        peak_bed_deficit=3.2, total_unmet_admissions=9.5, projections=[1, 2, 3],
    )
    response = SimpleNamespace(
        simulation_id="SIM-1", outcome=outcome,
        baseline_summary={"occupied_beds": 21, "total_beds": 23, "daily_admission_baseline": 4.0},
        model_dump=lambda mode=None: {"simulation_id": "SIM-1"},
    )

    class FakeSim:
        async def run_simulation(self, request, user):
            assert request.parameters.department_id == "ICU"
            assert request.parameters.admission_surge_pct == 40.0
            return response

    res = await RunWhatIfScenarioTool(FakeSim()).execute(
        {"department_id": "icu", "admission_surge_pct": 40, "horizon_days": 7}, CTX
    )
    assert "peak occupancy 112%" in res.output_summary
    assert "first full on 2026-12-12" in res.output_summary
    assert "9.5 patients could not be admitted" in res.output_summary


@pytest.mark.asyncio
async def test_resource_inventory_filters_by_department():
    rows = [{"name": "Ventilators", "department_id": "ICU", "quantity_total": 20, "quantity_available": 7,
             "unit": "units", "status": "OPERATIONAL"}]

    class Cursor:
        def __init__(self, items):
            self.items = items

        def sort(self, *_):
            return self

        def __aiter__(self):
            self._it = iter(self.items)
            return self

        async def __anext__(self):
            try:
                return next(self._it)
            except StopIteration:
                raise StopAsyncIteration from None

    class Coll:
        def find(self, query, projection):
            assert query == {"department_id": "ICU"}
            return Cursor(rows)

    res = await GetResourceInventoryTool({"resources": Coll()}).execute({"department_id": "ICU"}, CTX)
    assert "7 of 20 units available (35% free)" in res.output_summary


# ── Planner (offline / mock provider) ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_mock_planner_calls_live_tools_then_answers_from_their_output():
    tools = [GetDepartmentStatusTool(FakeAnalytics()), GetHospitalForecastTool(FakeForecasts())]
    planner = AgentPlanner(provider=MockLLMProvider(), tools=tools)
    task = "How full is the ICU and will it run out of beds this week?"

    plan = await planner.understand_and_plan(task)
    assert plan.task_type == "OPERATIONS"
    assert planner.plan_delegation(task, plan, available_specialists=[]).should_delegate is False

    history: list[dict] = []
    for _ in range(2):
        d = await planner.plan_next_action(task, history)
        assert d.decision == "CALL_TOOL"
        res = await planner.tools[d.tool_name].execute(d.arguments, CTX)
        history.append({"tool_name": d.tool_name, "arguments": d.arguments, "output_summary": res.output_summary})

    final = await planner.plan_next_action(task, history)
    assert final.decision == "FINAL_ANSWER"
    assert "91%" in final.answer and "backtest MAE" in final.answer
