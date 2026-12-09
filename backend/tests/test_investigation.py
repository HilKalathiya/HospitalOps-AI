"""Tests for the monitoring → investigation → approval pipeline (chunks 6.3-6.5)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.services.investigation import (
    InvestigationService,
    forecast_findings,
    occupancy_findings,
    pick_focus,
    summarize_solver_notes,
    surge_assumption,
    trend_findings,
)

# ── Pure monitor rules ────────────────────────────────────────────────────────


def _dept(dept_id: str, occ: float, available: int = 3) -> dict[str, Any]:
    return {"department_id": dept_id, "name": dept_id.title(), "occupancy_pct": occ, "available": available}


def test_occupancy_thresholds() -> None:
    f = occupancy_findings([_dept("GEN", 97), _dept("ICU", 91, 1), _dept("MAT", 86), _dept("ORT", 70)])
    sev = {x["department_id"]: x["severity"] for x in f}
    assert sev == {"GEN": "CRITICAL", "ICU": "HIGH", "MAT": "HIGH"}
    assert "1 free bed)" in next(x["message"] for x in f if x["department_id"] == "ICU")


def test_trend_needs_growth_and_volume() -> None:
    dept = _dept("ER", 70)
    flat = [{"total_admissions": 10}] * 14
    assert trend_findings(dept, flat) == []
    rising = [{"total_admissions": 10}] * 7 + [{"total_admissions": 13}] * 7
    out = trend_findings(dept, rising)
    assert len(out) == 1 and out[0]["value"] == pytest.approx(30.0)
    # +50% but only 0.5 extra admissions a day: too small to matter
    tiny = [{"total_admissions": 1}] * 7 + [{"total_admissions": 1.5}] * 7
    assert trend_findings(dept, tiny) == []


def test_forecast_breach_only_when_upper_reaches_capacity() -> None:
    fc = {
        "GEN": {"name": "Gen", "capacity": 10, "upper": [8.0, 9.5, 10.2], "point": [8, 9, 9]},
        "ICU": {"name": "Icu", "capacity": 10, "upper": [8.0, 9.0, 9.9], "point": [8, 8, 8]},
    }
    out = forecast_findings(fc, ["d1", "d2", "d3"])
    assert [x["department_id"] for x in out] == ["GEN"]
    assert "d3" in out[0]["message"]


def test_pick_focus_prefers_most_severe_then_most_findings() -> None:
    findings = [
        {"department_id": "A", "severity": "HIGH"},
        {"department_id": "B", "severity": "CRITICAL"},
        {"department_id": "C", "severity": "CRITICAL"},
        {"department_id": "C", "severity": "MEDIUM"},
    ]
    assert pick_focus(findings) == "C"
    assert pick_focus([]) is None


def test_surge_assumption_uses_observed_growth_else_stress_test() -> None:
    pct, text = surge_assumption([{"type": "ADMISSION_TREND", "value": 33.4}])
    assert pct == 33.0 and "observed" in text
    pct, text = surge_assumption([{"type": "OCCUPANCY", "value": 95}])
    assert pct == 20.0 and "stress" in text


def test_solver_notes_collapse_binding_lines() -> None:
    notes = [
        "Optimal allocation found.",
        "Averts 4 patient-days.",
        *[f"Binding Operational Limit: Resource Inventory for 'STAFF_X' fully utilized at Step {i} (5/5 units)." for i in range(5)],
    ]
    out = summarize_solver_notes(notes)
    assert out[0] == "Averts 4 patient-days."
    assert len(out) == 2 and "STAFF_X" in out[1] and "5 of" in out[1]


# ── Approval + audit with an in-memory collection fake ────────────────────────


class _Cursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self.docs = docs

    def sort(self, key: str, direction: int) -> _Cursor:
        self.docs.sort(key=lambda d: d.get(key), reverse=direction < 0)
        return self

    def limit(self, n: int) -> _Cursor:
        self.docs = self.docs[:n]
        return self

    def __aiter__(self):
        async def gen():
            for d in self.docs:
                yield d

        return gen()


def _match(doc: dict[str, Any], q: dict[str, Any]) -> bool:
    for k, v in q.items():
        cur: Any = doc
        for part in k.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if isinstance(v, dict) and "$in" in v:
            if cur not in v["$in"]:
                return False
        elif cur != v:
            return False
    return True


class _Coll:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def insert_one(self, doc: dict[str, Any]) -> None:
        self.docs.append(dict(doc))

    async def find_one(self, q: dict[str, Any], proj: Any = None) -> dict[str, Any] | None:
        return next((dict(d) for d in self.docs if _match(d, q)), None)

    def find(self, q: dict[str, Any], proj: Any = None) -> _Cursor:
        return _Cursor([dict(d) for d in self.docs if _match(d, q)])

    async def update_one(self, q: dict[str, Any], upd: dict[str, Any]) -> Any:
        for d in self.docs:
            if _match(d, q):
                d.update(upd["$set"])
                return SimpleNamespace(modified_count=1)
        return SimpleNamespace(modified_count=0)

    async def update_many(self, q: dict[str, Any], upd: dict[str, Any]) -> Any:
        n = 0
        for d in self.docs:
            if _match(d, q):
                d.update(upd["$set"])
                n += 1
        return SimpleNamespace(modified_count=n)


class _Db(dict):
    def __missing__(self, key: str) -> _Coll:
        self[key] = _Coll()
        return self[key]


def _seed() -> tuple[_Db, InvestigationService]:
    db = _Db()
    now = datetime.now(UTC)
    db["recommendations"].docs.append({
        "recommendation_id": "REC-1", "status": "PENDING", "agent_id": "monitoring_investigation_agent",
        "summary": "GEN will be short of beds.", "tools_used": ["simulation"], "actions": ["Open 5 surge beds."],
        "created_at": now,
    })
    db["alerts"].docs.append({"alert_id": "ALT-1", "status": "OPEN", "metadata": {"recommendation_id": "REC-1"}})
    return db, InvestigationService(db)


ACTOR = SimpleNamespace(user_id="u1", name="Ops Lead")


def test_decide_approves_writes_audit_and_resolves_alert() -> None:
    db, svc = _seed()
    rec = asyncio.run(svc.decide("REC-1", "approved", "Bed huddle agreed", ACTOR))
    assert rec["status"] == "APPROVED" and rec["decision"]["by_name"] == "Ops Lead"
    [audit] = db["audit_logs"].docs
    assert audit["action"] == "RECOMMENDATION_APPROVED"
    assert audit["details"]["agent_decision"] == "GEN will be short of beds."
    assert audit["details"]["reason"] == "Bed huddle agreed"
    assert audit["details"]["tools_used"] == ["simulation"]
    assert db["alerts"].docs[0]["status"] == "RESOLVED"
    trail = asyncio.run(svc.audit_trail("REC-1"))
    assert [t["action"] for t in trail] == ["RECOMMENDATION_APPROVED"]


def test_decide_rejects_second_decision_and_bad_input() -> None:
    db, svc = _seed()
    with pytest.raises(ValueError, match="reason"):
        asyncio.run(svc.decide("REC-1", "REJECTED", "  ", ACTOR))
    with pytest.raises(ValueError, match="changed actions"):
        asyncio.run(svc.decide("REC-1", "MODIFIED", "Fewer beds", ACTOR))
    with pytest.raises(ValueError, match="one of"):
        asyncio.run(svc.decide("REC-1", "MAYBE", "Hmm hmm", ACTOR))
    with pytest.raises(LookupError):
        asyncio.run(svc.decide("REC-404", "REJECTED", "Not real", ACTOR))
    rec = asyncio.run(svc.decide("REC-1", "MODIFIED", "Only 3 beds staffed", ACTOR, ["Open 3 surge beds."]))
    assert rec["decision"]["modified_actions"] == ["Open 3 surge beds."]
    with pytest.raises(ValueError, match="already"):
        asyncio.run(svc.decide("REC-1", "APPROVED", "Changed mind", ACTOR))
    assert len(db["audit_logs"].docs) == 1


# ── API: RBAC + status codes ──────────────────────────────────────────────────


def _api(role_name: str, db: _Db):
    from fastapi.testclient import TestClient

    from app.api.dependencies import get_current_user
    from app.database.client import get_database
    from app.main import app
    from app.models.user import Role, UserDocument

    user = UserDocument(user_id="u1", email="u1@x.test", name="Ops Lead", password_hash="h", role=Role[role_name])
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_database] = lambda: db
    return TestClient(app), app


def test_api_decision_flow_and_rbac() -> None:
    db, _ = _seed()
    client, app = _api("DOCTOR", db)
    try:
        assert client.get("/api/v1/recommendations").status_code == 200  # doctors can read
        r = client.post("/api/v1/recommendations/REC-1/decision", json={"decision": "APPROVED", "reason": "fine"})
        assert r.status_code == 403  # but not decide
        assert client.post("/api/v1/investigations/run").status_code == 403

        client, app = _api("OPERATIONS_MANAGER", db)
        body = {"decision": "APPROVED", "reason": "Bed huddle agreed"}
        r = client.post("/api/v1/recommendations/REC-1/decision", json=body)
        assert r.status_code == 200 and r.json()["status"] == "APPROVED"
        assert client.post("/api/v1/recommendations/REC-1/decision", json=body).status_code == 409
        assert client.post("/api/v1/recommendations/NOPE/decision", json=body).status_code == 404
        audit = client.get("/api/v1/recommendations/REC-1/audit").json()
        assert audit[0]["details"]["decided_by"] == "Ops Lead"
    finally:
        app.dependency_overrides.clear()
