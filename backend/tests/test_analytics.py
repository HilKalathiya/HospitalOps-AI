"""Tests for the operational analytics calculations (pure functions)."""

from datetime import UTC, date, datetime

from app.services.analytics import daily_series, department_occupancy, diagnosis_mix, risk_level

DEPTS = [
    {"department_id": "ICU", "name": "ICU", "department_type": "ICU", "capacity": 4},
    {"department_id": "GEN", "name": "General", "department_type": "GENERAL_WARD", "capacity": 10},
]


def dt(day: int, hour: int = 12) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=UTC)


def test_risk_bands() -> None:
    assert risk_level(None) == "UNKNOWN"
    assert risk_level(50) == "LOW"
    assert risk_level(75) == "MODERATE"
    assert risk_level(85) == "HIGH"
    assert risk_level(95) == "CRITICAL"


def test_department_occupancy_excludes_maintenance_from_denominator() -> None:
    beds = [
        {"department_id": "ICU", "status": s}
        for s in ("OCCUPIED", "OCCUPIED", "OCCUPIED", "MAINTENANCE")
    ]
    row = department_occupancy(DEPTS, beds)[0]
    assert row["total_beds"] == 4
    assert row["occupied"] == 3
    assert row["occupancy_pct"] == 100.0  # 3 of 3 usable beds
    assert row["risk_level"] == "CRITICAL"


def test_daily_series_counts_and_end_of_day_census() -> None:
    admissions = [
        # ICU stay: in on day 1, out on day 3 -> census on day 1 and 2 only.
        {"department_id": "ICU", "admitted_at": dt(1), "discharged_at": dt(3), "emergency": True},
        # Ward patient still in bed.
        {"department_id": "GEN", "admitted_at": dt(2), "discharged_at": None, "emergency": False},
        # Admitted before the window and still in bed: census, not an admission.
        {"department_id": "GEN", "admitted_at": datetime(2026, 11, 20, tzinfo=UTC),
         "discharged_at": None, "emergency": False},
        # Cancelled admissions are ignored.
        {"department_id": "GEN", "admitted_at": dt(2), "discharged_at": None, "status": "CANCELLED"},
    ]
    rows = daily_series(admissions, DEPTS, date(2026, 12, 1), date(2026, 12, 3))
    assert [r["total_admissions"] for r in rows] == [1, 1, 0]
    assert [r["emergency_admissions"] for r in rows] == [1, 0, 0]
    assert [r["icu_admissions"] for r in rows] == [1, 0, 0]
    assert [r["discharges"] for r in rows] == [0, 0, 1]
    assert [r["icu_census"] for r in rows] == [1, 1, 0]
    assert [r["ward_census"] for r in rows] == [1, 2, 2]
    assert rows[0]["icu_occupancy_pct"] == 25.0
    assert rows[1]["ward_occupancy_pct"] == 20.0


def test_daily_series_rolling_average_needs_full_window() -> None:
    admissions = [
        {"department_id": "GEN", "admitted_at": dt(d), "discharged_at": dt(d, 20)}
        for d in range(1, 9)
    ]
    rows = daily_series(admissions, DEPTS, date(2026, 12, 1), date(2026, 12, 8))
    assert rows[5]["rolling_7_day_avg"] is None
    assert rows[6]["rolling_7_day_avg"] == 1.0
    assert rows[0]["rolling_30_day_avg"] is None


def test_diagnosis_mix_shares() -> None:
    since = dt(1, 0)
    patients = [
        {"admitted_at": dt(2), "diagnosis_category": "Cardiac"},
        {"admitted_at": dt(2), "diagnosis_category": "Cardiac"},
        {"admitted_at": dt(2), "diagnosis_category": None},
        {"admitted_at": datetime(2026, 11, 1, tzinfo=UTC), "diagnosis_category": "Old"},
    ]
    mix = diagnosis_mix(patients, since)
    assert mix[0] == {"diagnosis_category": "Cardiac", "admissions": 2, "share_pct": 66.7}
    assert {m["diagnosis_category"] for m in mix} == {"Cardiac", "Unspecified"}
