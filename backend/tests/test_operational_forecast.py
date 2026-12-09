"""Tests for operational forecast model selection and intervals."""

import numpy as np

from app.services.operational_forecast import backtest, forecast_series, seasonal_naive


def weekly_series(weeks: int = 12, noise: float = 0.0, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    pattern = np.array([30, 28, 27, 26, 25, 18, 20], dtype=float)
    return np.tile(pattern, weeks) + rng.normal(0, noise, 7 * weeks)


def test_seasonal_naive_repeats_last_week() -> None:
    y = weekly_series(3)
    assert list(seasonal_naive(y, 7)) == list(y[-7:])


def test_backtest_is_exact_on_perfect_weekly_pattern() -> None:
    bt = backtest(weekly_series(10), seasonal_naive, 7)
    assert bt is not None
    assert bt.mae == 0.0
    assert bt.errors.shape == (4, 7)


def test_selection_and_intervals_are_well_formed() -> None:
    y = weekly_series(14, noise=2.0, seed=1)
    out = forecast_series(y, 10)
    assert out["model"] == out["candidates"][0]["model"]
    maes = [c["mae"] for c in out["candidates"]]
    assert maes == sorted(maes)
    assert len(out["point"]) == len(out["lower"]) == len(out["upper"]) == 10
    for lo, p, hi in zip(out["lower"], out["point"], out["upper"], strict=True):
        assert 0 <= lo <= p <= hi


def test_failing_model_is_excluded() -> None:
    def broken(y: np.ndarray, h: int) -> np.ndarray:
        raise RuntimeError("cannot fit")

    assert backtest(weekly_series(8), broken, 7) is None
    nan_model = lambda y, h: np.full(h, np.nan)  # noqa: E731
    assert backtest(weekly_series(8), nan_model, 7) is None
