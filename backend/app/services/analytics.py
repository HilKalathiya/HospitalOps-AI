"""
HospitalOps AI — Operational analytics (Phase 2/3 of the build plan).

Turns the live operational collections (departments, beds, admissions,
resources) into the numbers the dashboard, the monitoring agent and the
command center use:

  * current KPIs and per-department occupancy (from the beds collection)
  * a daily series with admissions, emergency/ICU admissions, discharges,
    end-of-day ICU and ward occupancy, calendar features and rolling means
  * diagnosis mix over a window

All calculations are deterministic Python. The pure functions take plain dicts
so they can be unit-tested without MongoDB.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

# Occupancy bands used for risk labels everywhere in the product.
RISK_BANDS: list[tuple[float, str]] = [(95.0, "CRITICAL"), (85.0, "HIGH"), (75.0, "MODERATE")]

# National holidays used as a calendar feature (India, 2025-2027). A demand
# model only needs to know "is this a public holiday", not which one.
PUBLIC_HOLIDAYS: set[date] = {
    date(2025, 1, 26), date(2025, 3, 14), date(2025, 8, 15), date(2025, 10, 2),
    date(2025, 10, 20), date(2025, 12, 25),
    date(2026, 1, 26), date(2026, 3, 4), date(2026, 8, 15), date(2026, 10, 2),
    date(2026, 11, 8), date(2026, 12, 25),
    date(2027, 1, 26), date(2027, 3, 22), date(2027, 8, 15), date(2027, 10, 2),
    date(2027, 10, 29), date(2027, 12, 25),
}


def risk_level(occupancy_pct: float | None) -> str:
    if occupancy_pct is None:
        return "UNKNOWN"
    for threshold, label in RISK_BANDS:
        if occupancy_pct >= threshold:
            return label
    return "LOW"


def _pct(part: float, whole: float) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def department_occupancy(departments: list[dict], beds: list[dict]) -> list[dict[str, Any]]:
    """Per-department bed state from the beds collection (the source of truth)."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for bed in beds:
        counts[bed["department_id"]][bed["status"]] += 1
    rows = []
    for dept in departments:
        c = counts.get(dept["department_id"], Counter())
        total = sum(c.values())
        usable = total - c["MAINTENANCE"]
        occ = _pct(c["OCCUPIED"], usable)
        rows.append({
            "department_id": dept["department_id"],
            "name": dept["name"],
            "department_type": dept["department_type"],
            "total_beds": total,
            "occupied": c["OCCUPIED"],
            "available": c["AVAILABLE"],
            "reserved": c["RESERVED"],
            "maintenance": c["MAINTENANCE"],
            "occupancy_pct": occ,
            "risk_level": risk_level(occ),
        })
    return rows


def daily_series(
    admissions: list[dict],
    departments: list[dict],
    start: date,
    end: date,
) -> list[dict[str, Any]]:
    """
    One row per calendar day (UTC) in [start, end].

    Occupancy is the number of admissions in a bed at the end of the day
    (admitted on or before 23:59:59 and not yet discharged), divided by the
    department's bed capacity.
    """
    dtype = {d["department_id"]: d["department_type"] for d in departments}
    icu_capacity = sum(d.get("capacity") or 0 for d in departments if d["department_type"] == "ICU")
    ward_capacity = sum(d.get("capacity") or 0 for d in departments if d["department_type"] != "ICU")

    n_days = (end - start).days + 1
    adm = [0] * n_days
    emerg = [0] * n_days
    icu_adm = [0] * n_days
    dis = [0] * n_days
    # Difference arrays for end-of-day census.
    icu_delta = [0] * (n_days + 1)
    ward_delta = [0] * (n_days + 1)

    for a in admissions:
        t_in = _aware(a["admitted_at"])
        t_out = _aware(a.get("discharged_at"))
        if a.get("status") == "CANCELLED" or t_in is None:
            continue
        is_icu = dtype.get(a["department_id"]) == "ICU"
        i_in = (t_in.date() - start).days
        if 0 <= i_in < n_days:
            adm[i_in] += 1
            emerg[i_in] += 1 if a.get("emergency") else 0
            icu_adm[i_in] += 1 if is_icu else 0
        if t_out is not None:
            i_out = (t_out.date() - start).days
            if 0 <= i_out < n_days:
                dis[i_out] += 1
        # Census contribution: present at end of day d if admitted on/before d
        # and discharged after d (discharge on day d means gone by end of d).
        first = max(i_in, 0)
        last_excl = n_days if t_out is None else min((t_out.date() - start).days, n_days)
        if first >= n_days or last_excl <= first:
            continue
        delta = icu_delta if is_icu else ward_delta
        delta[first] += 1
        delta[last_excl] -= 1

    rows = []
    icu_census = ward_census = 0
    for i in range(n_days):
        d = start + timedelta(days=i)
        icu_census += icu_delta[i]
        ward_census += ward_delta[i]
        rows.append({
            "date": d.isoformat(),
            "total_admissions": adm[i],
            "emergency_admissions": emerg[i],
            "icu_admissions": icu_adm[i],
            "discharges": dis[i],
            "icu_census": icu_census,
            "ward_census": ward_census,
            "icu_occupancy_pct": _pct(icu_census, icu_capacity),
            "ward_occupancy_pct": _pct(ward_census, ward_capacity),
            "day_of_week": d.weekday(),
            "month": d.month,
            "is_weekend": d.weekday() >= 5,
            "is_holiday": d in PUBLIC_HOLIDAYS,
        })
    for window in (7, 14, 30):
        key = f"rolling_{window}_day_avg"
        running = 0
        for i, row in enumerate(rows):
            running += row["total_admissions"]
            if i >= window:
                running -= rows[i - window]["total_admissions"]
            row[key] = round(running / window, 2) if i >= window - 1 else None
    return rows


def diagnosis_mix(patients: list[dict], since: datetime) -> list[dict[str, Any]]:
    c: Counter = Counter()
    for p in patients:
        t = _aware(p.get("admitted_at"))
        if t and t >= since:
            c[p.get("diagnosis_category") or "Unspecified"] += 1
    total = sum(c.values())
    return [
        {"diagnosis_category": k, "admissions": v, "share_pct": _pct(v, total)}
        for k, v in c.most_common()
    ]


class AnalyticsService:
    """Reads the operational collections and applies the pure functions above."""

    def __init__(self, db: AsyncIOMotorDatabase) -> None:  # type: ignore[type-arg]
        self.db = db

    async def _departments(self) -> list[dict]:
        return await self.db["departments"].find({"is_active": True}, {"_id": 0}).to_list(None)

    async def _beds(self) -> list[dict]:
        return await self.db["beds"].find(
            {}, {"_id": 0, "department_id": 1, "status": 1, "is_icu": 1}
        ).to_list(None)

    async def overview(self, now: datetime | None = None) -> dict[str, Any]:
        now = now or datetime.now(tz=UTC)
        depts = await self._departments()
        beds = await self._beds()
        by_dept = department_occupancy(depts, beds)

        day_ago = now - timedelta(hours=24)
        adm = self.db["admissions"]
        admitted_24h = await adm.count_documents({"admitted_at": {"$gte": day_ago}})
        emergency_24h = await adm.count_documents({"admitted_at": {"$gte": day_ago}, "emergency": True})
        discharged_24h = await adm.count_documents({"discharged_at": {"$gte": day_ago}})
        active = await adm.count_documents({"status": "ACTIVE"})

        icu = [r for r in by_dept if r["department_type"] == "ICU"]
        er = [r for r in by_dept if r["department_type"] == "EMERGENCY"]
        wards = [r for r in by_dept if r["department_type"] not in ("ICU", "EMERGENCY")]

        def group(rows: list[dict]) -> dict[str, Any]:
            occupied = sum(r["occupied"] for r in rows)
            usable = sum(r["total_beds"] - r["maintenance"] for r in rows)
            available = sum(r["available"] for r in rows)
            occ = _pct(occupied, usable)
            return {"occupied": occupied, "usable_beds": usable, "available": available,
                    "occupancy_pct": occ, "risk_level": risk_level(occ)}

        icu_g, er_g, ward_g, all_g = group(icu), group(er), group(wards), group(by_dept)
        levels = ["LOW", "MODERATE", "HIGH", "CRITICAL"]
        overall = max((g["risk_level"] for g in (icu_g, er_g, ward_g) if g["risk_level"] in levels),
                      key=levels.index, default="UNKNOWN")
        return {
            "as_of": now.isoformat(),
            "has_data": bool(beds),
            "overall_risk": overall,
            "kpis": {
                "active_inpatients": active,
                "admissions_24h": admitted_24h,
                "emergency_admissions_24h": emergency_24h,
                "discharges_24h": discharged_24h,
                "icu_occupancy_pct": icu_g["occupancy_pct"],
                "icu_available_beds": icu_g["available"],
                "hospital_occupancy_pct": all_g["occupancy_pct"],
                "available_beds": all_g["available"],
            },
            "groups": {"icu": icu_g, "emergency": er_g, "wards": ward_g, "hospital": all_g},
            "departments": by_dept,
        }

    async def daily(self, days: int = 90, now: datetime | None = None) -> list[dict[str, Any]]:
        now = now or datetime.now(tz=UTC)
        end = now.date()
        start = end - timedelta(days=days - 1)
        window_start = datetime.combine(start, datetime.min.time(), tzinfo=UTC)
        depts = await self._departments()
        # Anything still in a bed during the window matters for the census.
        admissions = await self.db["admissions"].find(
            {"$or": [{"discharged_at": None}, {"discharged_at": {"$gte": window_start}}]},
            {"_id": 0, "admitted_at": 1, "discharged_at": 1, "department_id": 1,
             "emergency": 1, "status": 1},
        ).to_list(None)
        return daily_series(admissions, depts, start, end)

    async def department_daily(self, department_id: str, days: int = 90) -> list[dict[str, Any]]:
        """
        Daily series for one department. The department is treated as the only
        "ICU-type" unit so `icu_census` / `icu_occupancy_pct` hold its census.
        """
        now = datetime.now(tz=UTC)
        end = now.date()
        start = end - timedelta(days=days - 1)
        window_start = datetime.combine(start, datetime.min.time(), tzinfo=UTC)
        dept = await self.db["departments"].find_one({"department_id": department_id}, {"_id": 0})
        if not dept:
            return []
        admissions = await self.db["admissions"].find(
            {"department_id": department_id,
             "$or": [{"discharged_at": None}, {"discharged_at": {"$gte": window_start}}]},
            {"_id": 0, "admitted_at": 1, "discharged_at": 1, "department_id": 1,
             "emergency": 1, "status": 1},
        ).to_list(None)
        return daily_series(admissions, [{**dept, "department_type": "ICU"}], start, end)

    async def diagnosis_mix(self, days: int = 30, now: datetime | None = None) -> list[dict[str, Any]]:
        now = now or datetime.now(tz=UTC)
        since = now - timedelta(days=days)
        patients = await self.db["patients"].find(
            {"admitted_at": {"$gte": since}}, {"_id": 0, "admitted_at": 1, "diagnosis_category": 1}
        ).to_list(None)
        return diagnosis_mix(patients, since)
