"""Similar past surges: analogue search over the hospital's own census."""

from app.agents.tools.operations_tools import plan_operations_calls
from app.services.surge_history import DayPoint, describe, find_similar_episodes


def _series(occ: list[float]) -> list[DayPoint]:
    return [
        DayPoint(f"2026-01-{i + 1:02d}" if i < 31 else f"2026-02-{i - 30:02d}", v, 10, 4)
        for i, v in enumerate(occ)
    ]


def test_finds_the_rising_period_not_the_falling_one() -> None:
    flat = [70.0] * 10
    rise = [80, 83, 86, 89, 92, 95, 97]  # days 10-16
    after_rise = [99, 100, 98, 96, 93, 90, 88]  # what followed
    fall = [97, 95, 92, 89, 86, 83, 80]  # same levels, opposite direction
    cur = [80, 83, 86, 89, 92, 95, 97]
    occ = flat + rise + after_rise + flat + fall + flat + cur
    res = find_similar_episodes(_series(occ), window=7, horizon=7, k=2)
    assert res["status"] == "ok"
    best = res["matches"][0]
    assert best["quality"] == "close"
    assert best["distance"] == 0.0
    assert best["next"]["peak_occupancy_pct"] == 100
    assert best["next"]["peak_on_day"] == 2
    assert best["next"]["days_at_or_above_95"] == 4
    # The falling window has the same values in reverse: it must not be the best match.
    assert all(m["trend_pts_per_day"] > 0 for m in res["matches"][:1])


def test_matches_do_not_overlap_each_other_or_the_current_window() -> None:
    occ = [70 + (i % 5) for i in range(60)]
    res = find_similar_episodes(_series(occ), window=7, horizon=7, k=3)
    ends = [m["end"] for m in res["matches"]]
    assert len(ends) == len(set(ends))
    cur_start = res["current"]["start"]
    assert all(m["end"] < cur_start for m in res["matches"])
    idx = sorted(int(e[-2:]) + (31 if e[5:7] == "02" else 0) for e in ends)
    assert all(b - a >= 7 for a, b in zip(idx, idx[1:], strict=False))


def test_short_history_is_reported_not_guessed() -> None:
    res = find_similar_episodes(_series([80.0] * 10), window=7, horizon=7)
    assert res["status"] == "not_enough_history"
    assert "Not enough history" in describe(res, "ICU")


def test_weak_match_is_labelled_as_such() -> None:
    occ = [50.0] * 40 + [90, 92, 94, 96, 98, 99, 100]
    res = find_similar_episodes(_series(occ), window=7, horizon=7)
    assert res["matches"][0]["quality"] == "weak"
    assert "Nothing in the history is a close match" in describe(res, "ICU")


def test_planner_routes_history_questions_to_the_tool() -> None:
    calls = plan_operations_calls("Have we seen this before in the ICU?")
    assert [c[0] for c in calls] == ["get_department_status", "find_similar_surges"]
    assert calls[1][1] == {"department_id": "ICU"}
    calls = plan_operations_calls("any similar previous surges?")
    assert calls[-1] == ("find_similar_surges", {}, calls[-1][2])
