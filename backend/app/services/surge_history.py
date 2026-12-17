"""
HospitalOps AI — "Have we seen this before?": similar past surges.

Compares the last `window` days of a department's (or the hospital's)
occupancy with every earlier window in its own history and returns the
closest matches, with what happened in the `horizon` days after each one
and any recommendation that was raised and decided at the time.

Pure analogue search over the hospital's own census: no model, no LLM.
Distance = RMS gap in occupancy (percentage points) + a penalty for a
different direction of travel, so "high and rising" does not match
"high and falling".
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import sqrt
from typing import Any

# A match closer than this many percentage points (RMS) is "close"; up to LOOSE is "loose".
CLOSE = 5.0
LOOSE = 10.0
SLOPE_WEIGHT = 0.5
HIGH_OCCUPANCY = 95.0


@dataclass(frozen=True)
class DayPoint:
    date: str
    occupancy_pct: float | None
    admissions: int = 0
    emergency_admissions: int = 0


def _slope(values: list[float]) -> float:
    """Least-squares slope in points per day."""
    n = len(values)
    if n < 2:
        return 0.0
    mx = (n - 1) / 2
    my = sum(values) / n
    num = sum((i - mx) * (v - my) for i, v in enumerate(values))
    den = sum((i - mx) ** 2 for i in range(n))
    return num / den


def _distance(a: list[float], b: list[float]) -> float:
    rms = sqrt(sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) / len(a))
    return rms + SLOPE_WEIGHT * abs(_slope(a) - _slope(b)) * len(a)


def match_quality(distance: float) -> str:
    if distance <= CLOSE:
        return "close"
    if distance <= LOOSE:
        return "loose"
    return "weak"


def find_similar_episodes(
    series: list[DayPoint], window: int = 7, horizon: int = 7, k: int = 3
) -> dict[str, Any]:
    """
    Return the current window and up to k non-overlapping past windows most like it.

    A past window qualifies only if its full `horizon` of follow-up days is
    known and it does not overlap the current window.
    """
    if window < 3 or horizon < 1:
        raise ValueError("window must be >= 3 and horizon >= 1")
    if len(series) < window * 2 + horizon:
        return {"status": "not_enough_history", "days_available": len(series), "matches": []}

    current = series[-window:]
    if any(p.occupancy_pct is None for p in current):
        return {"status": "no_current_occupancy", "matches": []}
    cur_occ = [float(p.occupancy_pct) for p in current]  # type: ignore[arg-type]
    cur_adm = sum(p.admissions for p in current) / window

    n = len(series)
    last_end = n - 1 - window  # past window must end before the current one starts
    candidates: list[tuple[float, int]] = []
    for end in range(window - 1, last_end + 1):
        if end + horizon > n - 1:
            continue
        seg = series[end - window + 1 : end + 1]
        if any(p.occupancy_pct is None for p in seg):
            continue
        candidates.append((_distance(cur_occ, [float(p.occupancy_pct) for p in seg]), end))  # type: ignore[arg-type]

    candidates.sort()
    chosen: list[tuple[float, int]] = []
    for dist, end in candidates:
        if all(abs(end - e) >= window for _, e in chosen):
            chosen.append((dist, end))
        if len(chosen) == k:
            break

    matches = []
    for dist, end in chosen:
        seg = series[end - window + 1 : end + 1]
        after = series[end + 1 : end + 1 + horizon]
        after_occ = [p.occupancy_pct for p in after if p.occupancy_pct is not None]
        peak = max(after_occ) if after_occ else None
        peak_day = next((i + 1 for i, p in enumerate(after) if p.occupancy_pct == peak), None)
        seg_occ = [float(p.occupancy_pct) for p in seg]  # type: ignore[arg-type]
        matches.append(
            {
                "start": seg[0].date,
                "end": seg[-1].date,
                "distance": round(dist, 1),
                "quality": match_quality(dist),
                "occupancy_at_end": round(seg_occ[-1], 1),
                "trend_pts_per_day": round(_slope(seg_occ), 2),
                "admissions_per_day": round(sum(p.admissions for p in seg) / window, 1),
                "emergency_share_pct": _share(
                    sum(p.emergency_admissions for p in seg), sum(p.admissions for p in seg)
                ),
                "next": {
                    "days": len(after),
                    "peak_occupancy_pct": None if peak is None else round(peak, 1),
                    "peak_on_day": peak_day,
                    "days_at_or_above_95": sum(1 for v in after_occ if v >= HIGH_OCCUPANCY),
                    "occupancy_at_end": None if not after_occ else round(after_occ[-1], 1),
                },
            }
        )

    return {
        "status": "ok" if matches else "no_match",
        "window_days": window,
        "horizon_days": horizon,
        "current": {
            "start": current[0].date,
            "end": current[-1].date,
            "occupancy_at_end": round(cur_occ[-1], 1),
            "trend_pts_per_day": round(_slope(cur_occ), 2),
            "admissions_per_day": round(cur_adm, 1),
        },
        "matches": matches,
    }


def _share(part: int, whole: int) -> float | None:
    return None if whole == 0 else round(100 * part / whole, 1)


def describe(result: dict[str, Any], label: str) -> str:
    """Plain-language summary. Says so when nothing in the history is really similar."""
    status = result.get("status")
    if status == "not_enough_history":
        return f"Not enough history for {label} to look for similar periods ({result['days_available']} days)."
    if status == "no_current_occupancy":
        return f"No occupancy figures for {label} in the last few days, so there is nothing to compare."
    if not result["matches"]:
        return f"No earlier period in {label}'s history could be compared."
    cur = result["current"]
    lines = [
        f"{label} over the last {result['window_days']} days: {cur['occupancy_at_end']:.0f}% of all beds occupied at the end, "
        f"moving {cur['trend_pts_per_day']:+.1f} points/day, {cur['admissions_per_day']:.1f} admissions/day."
    ]
    best = result["matches"][0]
    if best["quality"] == "weak":
        lines.append(
            f"Nothing in the history is a close match: the nearest period ({best['start']} to {best['end']}) "
            f"is {best['distance']:.0f} points away. Treat it as a rough reference only."
        )
    for m in result["matches"]:
        nxt = m["next"]
        outcome = (
            "no occupancy data afterwards"
            if nxt["peak_occupancy_pct"] is None
            else f"over the next {nxt['days']} days it peaked at {nxt['peak_occupancy_pct']:.0f}% on day "
            f"{nxt['peak_on_day']}, spent {nxt['days_at_or_above_95']} day(s) at 95% or more, "
            f"and ended at {nxt['occupancy_at_end']:.0f}%"
        )
        lines.append(
            f"- {m['start']} to {m['end']} ({m['quality']} match, {m['distance']:.1f} pts): ended at "
            f"{m['occupancy_at_end']:.0f}%, {m['trend_pts_per_day']:+.1f} pts/day, "
            f"{m['admissions_per_day']:.1f} admissions/day; {outcome}."
        )
        for r in m.get("responses", []):
            lines.append(f"  Response then: {r['title']} ({r['status'].lower()}).")
    return "\n".join(lines)


async def attach_responses(db: Any, result: dict[str, Any], department_id: str | None) -> None:
    """Add recommendations raised during each matched window and its follow-up."""
    if db is None:
        return
    for m in result.get("matches", []):
        start = datetime.fromisoformat(m["start"]).replace(tzinfo=UTC)
        stop = datetime.fromisoformat(m["end"]).replace(tzinfo=UTC) + timedelta(
            days=m["next"]["days"] + 1
        )
        query: dict[str, Any] = {"created_at": {"$gte": start, "$lt": stop}}
        if department_id:
            query["department_id"] = department_id
        rows = (
            await db["recommendations"]
            .find(query, {"_id": 0, "recommendation_id": 1, "title": 1, "status": 1})
            .to_list(5)
        )
        m["responses"] = rows
