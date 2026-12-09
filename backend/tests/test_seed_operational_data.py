"""Invariants of the synthetic hospital generator."""

import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import seed_operational_data as seed  # noqa: E402

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def test_generator_is_deterministic() -> None:
    a = seed.generate(30, 7, 1.5, 3, NOW)
    b = seed.generate(30, 7, 1.5, 3, NOW)
    assert [x["admission_id"] for x in a["admissions"]] == [x["admission_id"] for x in b["admissions"]]


def test_no_bed_is_double_booked_and_states_agree() -> None:
    data = seed.generate(60, 10, 1.5, 13, NOW)
    stays = defaultdict(list)
    for adm in data["admissions"]:
        stays[adm["bed_id"]].append((adm["admitted_at"], adm["discharged_at"] or NOW))
    for intervals in stays.values():
        intervals.sort()
        for (_, end), (start, _) in zip(intervals, intervals[1:], strict=False):
            assert start >= end, "two admissions overlap in the same bed"

    active = {a["bed_id"]: a for a in data["admissions"] if a["status"] == "ACTIVE"}
    for bed in data["beds"]:
        if bed["status"] == "OCCUPIED":
            assert bed["bed_id"] in active
            assert bed["patient_id"] == active[bed["bed_id"]]["patient_id"]
        else:
            assert bed["bed_id"] not in active
    assert all(a["discharged_at"] is None for a in active.values())


def test_capacity_and_resources_are_consistent() -> None:
    data = seed.generate(30, 7, 1.5, 1, NOW)
    for dept in data["departments"]:
        assert dept["capacity"] == sum(b["department_id"] == dept["department_id"] for b in data["beds"])
    for res in data["resources"]:
        assert 0 <= res["quantity_available"] <= res["quantity_total"]
        assert res["quantity_available"] + res["quantity_reserved"] <= res["quantity_total"]
