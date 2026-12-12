"""Tests for metrics.py. All prices here are invented test inputs.

Three kinds of evidence:
1. Worked examples small enough to check by hand.
2. Properties that must hold for any correct implementation.
3. A second calculation in plain Python, without pandas or NumPy.
"""

import math
import random
import statistics

import pandas as pd
import pytest

from fin_research.metrics import (
    annualized_volatility,
    daily_returns,
    drawdown_series,
    max_drawdown,
    moving_average,
)


def make_prices(*values):
    dates = pd.date_range("2024-01-01", periods=len(values), freq="D")
    return pd.Series(values, index=dates, dtype=float)


@pytest.fixture
def prices():
    return make_prices(100, 110, 99, 108.9)


# --- 1. Worked examples ---------------------------------------------------


def test_daily_returns_by_hand(prices):
    result = daily_returns(prices)
    assert math.isnan(result.iloc[0])
    assert result.iloc[1:].tolist() == pytest.approx([0.10, -0.10, 0.10])


def test_annualized_volatility_by_hand(prices):
    # Mean return = 1/30. Deviations: 2/30, -4/30, 2/30.
    # Sum of squares = 24/900. Divide by n-1 = 2: variance = 12/900.
    expected = math.sqrt(12 / 900) * math.sqrt(252)  # about 1.8330
    assert annualized_volatility(daily_returns(prices)) == pytest.approx(expected)


def test_drawdowns_by_hand(prices):
    # Running peak: 100, 110, 110, 110.
    assert drawdown_series(prices).tolist() == pytest.approx([0, 0, -0.10, -0.01])


def test_max_drawdown_reports_value_and_dates(prices):
    result = max_drawdown(prices)
    assert result.value == pytest.approx(-0.10)
    assert result.peak_date == pd.Timestamp("2024-01-02")
    assert result.trough_date == pd.Timestamp("2024-01-03")


def test_moving_average_by_hand(prices):
    result = moving_average(prices, 2)
    assert math.isnan(result.iloc[0])
    assert result.iloc[1:].tolist() == pytest.approx([105, 104.5, 103.95])


# --- 2. Properties and edge cases -----------------------------------------


def test_constant_prices_have_no_risk():
    flat = make_prices(50, 50, 50, 50)
    assert annualized_volatility(daily_returns(flat)) == 0
    assert max_drawdown(flat).value == 0


def test_rising_prices_have_no_drawdown_dates():
    result = max_drawdown(make_prices(1, 2, 3))
    assert (result.value, result.peak_date, result.trough_date) == (0, None, None)


def test_scaling_prices_does_not_change_returns(prices):
    pd.testing.assert_series_equal(daily_returns(prices), daily_returns(prices * 10))


def test_max_drawdown_ignores_a_later_higher_peak():
    # Lowest price (50) comes first and the highest (200) last: neither the
    # overall minimum nor the overall maximum belongs to the worst fall.
    result = max_drawdown(make_prices(50, 100, 60, 200, 180))
    assert result.value == pytest.approx(-0.40)
    assert result.peak_date == pd.Timestamp("2024-01-02")
    assert result.trough_date == pd.Timestamp("2024-01-03")


def test_repeated_peak_uses_the_latest_date():
    result = max_drawdown(make_prices(100, 90, 100, 50))
    assert result.peak_date == pd.Timestamp("2024-01-03")


def test_window_longer_than_history_is_all_missing(prices):
    assert moving_average(prices, 5).isna().all()


def test_periods_per_year_scales_by_square_root(prices):
    returns = daily_returns(prices)
    ratio = annualized_volatility(returns, 365) / annualized_volatility(returns, 252)
    assert ratio == pytest.approx(math.sqrt(365 / 252))


def test_input_is_not_modified(prices):
    original = prices.copy()
    daily_returns(prices)
    max_drawdown(prices)
    moving_average(prices, 2)
    pd.testing.assert_series_equal(prices, original)


# --- 3. Independent calculation -------------------------------------------


def test_metrics_match_plain_python():
    rng = random.Random(42)  # Fixed seed: the same invented prices every run.
    values = [100.0]
    for _ in range(499):
        values.append(values[-1] * (1 + rng.gauss(0.0003, 0.015)))
    series = make_prices(*values)

    returns = [b / a - 1 for a, b in zip(values, values[1:])]
    worst = min(
        later / earlier - 1
        for i, earlier in enumerate(values)
        for later in values[i:]
    )
    averages = [sum(values[i - 49 : i + 1]) / 50 for i in range(49, 500)]

    actual_returns = daily_returns(series)
    assert actual_returns.iloc[1:].tolist() == pytest.approx(returns)
    assert annualized_volatility(actual_returns) == pytest.approx(
        statistics.stdev(returns) * math.sqrt(252)
    )
    assert max_drawdown(series).value == pytest.approx(worst)
    assert moving_average(series, 50).iloc[49:].tolist() == pytest.approx(averages)


# --- Bad input ------------------------------------------------------------


@pytest.mark.parametrize(
    ("bad_prices", "message"),
    [
        (make_prices(), "empty"),
        (make_prices(100, float("nan"), 110), "missing"),
        (make_prices(100, 0, 110), "positive"),
        (make_prices(100, -5, 110), "positive"),
        (make_prices(100, float("inf"), 110), "finite"),
        (make_prices(100, 110, 120).iloc[::-1], "ascending"),
        (make_prices(100, 110).iloc[[0, 0, 1]], "unique"),
    ],
    ids=["empty", "missing", "zero", "negative", "infinite", "unsorted", "duplicate"],
)
@pytest.mark.parametrize(
    "calculate", [daily_returns, max_drawdown, lambda p: moving_average(p, 2)],
    ids=["returns", "drawdown", "average"],
)
def test_bad_prices_are_rejected(calculate, bad_prices, message):
    with pytest.raises(ValueError, match=message):
        calculate(bad_prices)


def test_volatility_needs_two_returns():
    with pytest.raises(ValueError, match="at least 2 returns"):
        annualized_volatility(daily_returns(make_prices(100, 110)))


def test_volatility_rejects_a_gap_in_returns():
    with pytest.raises(ValueError, match="missing"):
        annualized_volatility(make_prices(0.01, float("nan"), 0.02))


def test_invalid_settings_are_rejected(prices):
    with pytest.raises(ValueError, match="window"):
        moving_average(prices, 0)
    with pytest.raises(ValueError, match="periods_per_year"):
        annualized_volatility(daily_returns(prices), 0)
