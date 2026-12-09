"""
HospitalOps AI — Operational forecasts for the live hospital.

The benchmark forecasts (app/ml, /forecast/admissions and /forecast/icu) are
trained on public research datasets (Hero DMC, NHSN). This module forecasts
*this* hospital from its own operational history, which is what the dashboard,
the monitoring agent and the command center need:

  targets   total_admissions, emergency_admissions, icu_census
  models    seasonal naive (weekly), 7-day moving average, Holt-Winters
            (additive weekly), SARIMA(1,0,1)x(1,0,1,7)
  selection rolling-origin backtest over the last 4 weeks (4 folds x 7-day
            horizon); lowest MAE wins. The same backtest gives empirical
            80% prediction intervals per horizon step, so every model gets
            honest intervals without model-specific assumptions.
  risk      ICU census forecasts are converted to occupancy against usable
            ICU beds and labelled with the same risk bands as the dashboard.

Everything is deterministic Python; the LLM never produces these numbers.
"""

from __future__ import annotations

import logging
import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np

from app.services.analytics import AnalyticsService, risk_level

logger = logging.getLogger(__name__)

TARGETS = {
    "total_admissions": "admissions/day",
    "emergency_admissions": "admissions/day",
    "icu_census": "occupied ICU beds",
}
SEASON = 7
FOLDS = 4
MAX_HORIZON = 14
HISTORY_DAYS = 120
CACHE_SECONDS = 300

Forecaster = Callable[[np.ndarray, int], np.ndarray]


def seasonal_naive(y: np.ndarray, h: int) -> np.ndarray:
    last_season = y[-SEASON:]
    return np.array([last_season[i % SEASON] for i in range(h)], dtype=float)


def moving_average(y: np.ndarray, h: int) -> np.ndarray:
    return np.full(h, float(np.mean(y[-7:])))


def holt_winters(y: np.ndarray, h: int) -> np.ndarray:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(
            y, trend="add", damped_trend=True, seasonal="add", seasonal_periods=SEASON,
            initialization_method="estimated",
        ).fit()
    return np.asarray(fit.forecast(h), dtype=float)


def sarima(y: np.ndarray, h: int) -> np.ndarray:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = SARIMAX(y, order=(1, 0, 1), seasonal_order=(1, 0, 1, SEASON), trend="c").fit(disp=False)
    return np.asarray(fit.forecast(h), dtype=float)


MODELS: dict[str, Forecaster] = {
    "seasonal_naive_7": seasonal_naive,
    "moving_average_7": moving_average,
    "holt_winters_damped": holt_winters,
    "sarima_101_101_7": sarima,
}


@dataclass
class Backtest:
    model: str
    mae: float
    rmse: float
    errors: np.ndarray  # shape (folds, horizon): actual - predicted


def backtest(y: np.ndarray, fn: Forecaster, horizon: int, folds: int = FOLDS) -> Backtest | None:
    errors = []
    for k in range(folds, 0, -1):
        cut = len(y) - k * horizon
        if cut < SEASON * 4:
            continue
        try:
            pred = fn(y[:cut], horizon)
        except Exception as exc:  # a model that fails to fit is simply not a candidate
            logger.warning("Backtest fit failed for %s: %s", getattr(fn, "__name__", fn), exc)
            return None
        if not np.all(np.isfinite(pred)):
            return None
        errors.append(y[cut:cut + horizon] - pred)
    if not errors:
        return None
    err = np.vstack(errors)
    return Backtest(
        model="",
        mae=float(np.mean(np.abs(err))),
        rmse=float(np.sqrt(np.mean(err**2))),
        errors=err,
    )


def forecast_series(y: np.ndarray, horizon: int) -> dict[str, Any]:
    """Select the best model by backtest MAE and forecast with 80% intervals."""
    results: list[Backtest] = []
    for name, fn in MODELS.items():
        bt = backtest(y, fn, SEASON)  # backtest on a fixed weekly horizon
        if bt is not None:
            bt.model = name
            results.append(bt)
    if not results:
        raise ValueError("Not enough history to evaluate any forecasting model.")
    results.sort(key=lambda r: (r.mae, r.rmse))
    best = results[0]
    point = np.clip(MODELS[best.model](y, horizon), 0, None)

    # Empirical interval: 10th/90th percentile of backtest errors at each step.
    # Steps beyond the backtest horizon reuse the last step, widened by sqrt(h).
    lo_q = np.percentile(best.errors, 10, axis=0)
    hi_q = np.percentile(best.errors, 90, axis=0)
    lower, upper = [], []
    for i in range(horizon):
        j = min(i, len(lo_q) - 1)
        widen = np.sqrt((i + 1) / (j + 1))
        # A biased model can have both quantiles on one side of zero; the
        # interval must still contain the point forecast.
        lower.append(max(0.0, min(point[i], point[i] + lo_q[j] * widen)))
        upper.append(max(point[i], point[i] + hi_q[j] * widen))

    naive = next((r for r in results if r.model == "seasonal_naive_7"), None)
    return {
        "model": best.model,
        "backtest_mae": round(best.mae, 2),
        "backtest_rmse": round(best.rmse, 2),
        "baseline_mae": round(naive.mae, 2) if naive else None,
        "beats_baseline": bool(naive and best.mae < naive.mae) if best.model != "seasonal_naive_7" else None,
        "candidates": [{"model": r.model, "mae": round(r.mae, 2), "rmse": round(r.rmse, 2)} for r in results],
        "point": [round(float(v), 2) for v in point],
        "lower": [round(float(v), 2) for v in lower],
        "upper": [round(float(v), 2) for v in upper],
    }


class OperationalForecastService:
    """Fits on the analytics daily series; results cached for a few minutes."""

    _cache: dict[tuple[str, int], tuple[float, dict[str, Any]]] = {}

    def __init__(self, analytics: AnalyticsService) -> None:
        self.analytics = analytics

    async def forecast(self, target: str, horizon: int = 7) -> dict[str, Any]:
        if target not in TARGETS:
            raise ValueError(f"Unknown target '{target}'. Use one of {sorted(TARGETS)}.")
        horizon = max(1, min(horizon, MAX_HORIZON))
        key = (target, horizon)
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
            return hit[1]

        rows = await self.analytics.daily(HISTORY_DAYS)
        # The current day is incomplete; forecast from the last full day.
        rows = rows[:-1]
        if len(rows) < SEASON * 6:
            raise ValueError("Not enough operational history (need at least 6 weeks).")
        y = np.array([r[target] for r in rows], dtype=float)
        result = forecast_series(y, horizon)

        last_day = date.fromisoformat(rows[-1]["date"])
        dates = [(last_day + timedelta(days=i + 1)).isoformat() for i in range(horizon)]
        payload: dict[str, Any] = {
            "target": target,
            "units": TARGETS[target],
            "horizon_days": horizon,
            "forecast_origin": rows[-1]["date"],
            "generated_at": datetime.now(tz=UTC).isoformat(),
            "source": "operational_history",
            "model": result["model"],
            "selection": {
                "method": f"rolling-origin backtest, {FOLDS} folds x {SEASON}-day horizon, lowest MAE",
                "backtest_mae": result["backtest_mae"],
                "backtest_rmse": result["backtest_rmse"],
                "seasonal_naive_mae": result["baseline_mae"],
                "beats_seasonal_naive": result["beats_baseline"],
                "candidates": result["candidates"],
            },
            "interval": "80% empirical (10th-90th percentile of backtest errors)",
            "history": [{"date": r["date"], "value": r[target]} for r in rows[-42:]],
            "predictions": [
                {"date": d, "value": p, "lower": lo, "upper": hi}
                for d, p, lo, hi in zip(dates, result["point"], result["lower"], result["upper"], strict=True)
            ],
        }

        if target == "icu_census":
            overview = await self.analytics.overview()
            capacity = overview["groups"]["icu"]["usable_beds"] or 0
            payload["capacity"] = capacity
            peak_i = int(np.argmax(result["point"]))
            for p in payload["predictions"]:
                occ = round(100 * p["value"] / capacity, 1) if capacity else None
                p["occupancy_pct"] = occ
                p["upper_occupancy_pct"] = round(100 * p["upper"] / capacity, 1) if capacity else None
                p["risk_level"] = risk_level(occ)
            breach = next((p for p in payload["predictions"] if capacity and p["upper"] >= capacity), None)
            payload["summary"] = {
                "peak_date": payload["predictions"][peak_i]["date"],
                "peak_census": payload["predictions"][peak_i]["value"],
                "peak_occupancy_pct": payload["predictions"][peak_i]["occupancy_pct"],
                "peak_risk_level": payload["predictions"][peak_i]["risk_level"],
                "first_possible_breach_date": breach["date"] if breach else None,
            }
        self._cache[key] = (time.monotonic(), payload)
        return payload

    async def summary(self, horizon: int = 7) -> dict[str, Any]:
        return {t: await self.forecast(t, horizon) for t in TARGETS}

    @classmethod
    def clear_cache(cls) -> None:
        cls._cache.clear()


async def department_demand_forecasts(
    analytics: AnalyticsService, horizon: int
) -> dict[str, dict[str, Any]]:
    """
    Census (occupied beds) forecast per department, for the optimizer.

    Returns {department_id: {"name", "capacity", "point", "upper", "model"}}.
    Cached together with the other operational forecasts.
    """
    key = ("__departments__", horizon)
    hit = OperationalForecastService._cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]

    overview = await analytics.overview()
    out: dict[str, dict[str, Any]] = {}
    for dept in overview["departments"]:
        rows = (await analytics.department_daily(dept["department_id"], HISTORY_DAYS))[:-1]
        y = np.array([r["icu_census"] for r in rows], dtype=float)
        if len(y) < SEASON * 6 or not np.any(y):
            continue
        res = forecast_series(y, horizon)
        out[dept["department_id"]] = {
            "name": dept["name"],
            "department_type": dept["department_type"],
            "capacity": dept["total_beds"] - dept["maintenance"],
            "current": dept["occupied"],
            "point": res["point"],
            "upper": res["upper"],
            "model": res["model"],
            "backtest_mae": res["backtest_mae"],
        }
    OperationalForecastService._cache[key] = (time.monotonic(), out)
    return out
