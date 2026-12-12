"""Tests for quality.py: break a good table in one way, check it is noticed."""

from datetime import date

import pandas as pd
import pytest

from fin_research.errors import DataQualityError
from fin_research.metrics import (
    annualized_volatility,
    daily_returns,
    max_drawdown,
    moving_average,
)
from fin_research.quality import check_prices
from fin_research.validation import DateRange

NAN = float("nan")
REQUESTED = DateRange(date(2024, 1, 1), date(2024, 1, 12))


@pytest.fixture
def prices():
    """Ten invented weekdays, Jan 1 to Jan 12, with nothing wrong."""
    index = pd.bdate_range("2024-01-01", "2024-01-12", name="date")
    close = pd.Series([100.0 + i for i in range(10)], index=index)
    return pd.DataFrame(
        {
            "open": close - 0.5,
            "high": close + 1,
            "low": close - 1,
            "close": close,
            "volume": 1000,
        }
    )


def only_warning(prices, requested=REQUESTED, windows=()):
    """Return the single warning, failing if there are none or several."""
    warnings = check_prices(prices, requested, windows).warnings
    assert len(warnings) == 1, warnings
    return warnings[0]


def test_good_prices_pass_unchanged(prices):
    result = check_prices(prices, REQUESTED, windows=[10])
    assert result.warnings == []
    pd.testing.assert_frame_equal(result.prices, prices)


# --- Unusable data ----------------------------------------------------------


def test_duplicate_dates_stop(prices):
    with pytest.raises(DataQualityError, match="1 date appeared more than once"):
        check_prices(prices.iloc[[0, 1, 1, 2, 3]], REQUESTED)


def test_unsorted_dates_stop(prices):
    with pytest.raises(DataQualityError, match="date order"):
        check_prices(prices.iloc[::-1], REQUESTED)


def test_missing_date_stops(prices):
    prices.index = prices.index[:-1].append(pd.DatetimeIndex([pd.NaT]))
    with pytest.raises(DataQualityError, match="no date"):
        check_prices(prices, REQUESTED)


@pytest.mark.parametrize("value", [0, -37.63, float("inf")])
def test_unusable_close_stops(prices, value):
    prices.loc["2024-01-03", "close"] = value
    with pytest.raises(DataQualityError, match="1 closing price .* on 2024-01-03"):
        check_prices(prices, REQUESTED)


def test_too_few_prices_stop(prices):
    with pytest.raises(DataQualityError, match="Only 2 days"):
        check_prices(prices.iloc[:2], REQUESTED)


def test_rows_without_a_close_do_not_count_as_usable(prices):
    prices.loc[prices.index[2:], "close"] = NAN
    with pytest.raises(DataQualityError, match="Only 2 days"):
        check_prices(prices, REQUESTED)


# --- Suspicious data ----------------------------------------------------------


def test_missing_close_is_removed_and_reported(prices):
    prices.loc["2024-01-03", "close"] = NAN
    original = prices.copy()
    result = check_prices(prices, REQUESTED)
    assert result.warnings == [
        "Removed 1 row with no closing price: 2024-01-03. "
        "The next return spans more than one session."
    ]
    pd.testing.assert_frame_equal(result.prices, original.drop(index="2024-01-03"))
    pd.testing.assert_frame_equal(prices, original)  # The input is untouched.


def test_late_start_and_early_end_are_reported(prices):
    early = DateRange(date(2023, 12, 1), date(2024, 1, 12))
    assert "start on 2024-01-01" in only_warning(prices, early)
    late = DateRange(date(2024, 1, 1), date(2024, 2, 1))
    assert "end on 2024-01-12" in only_warning(prices, late)


@pytest.mark.parametrize(("days", "should_warn"), [(7, False), (8, True)])
def test_gap_limit(prices, days, should_warn):
    moved = prices.index[5:] + pd.Timedelta(days=days - 3)  # Replaces a weekend.
    prices.index = prices.index[:5].append(moved)
    requested = DateRange(date(2024, 1, 1), prices.index[-1].date())
    warnings = check_prices(prices, requested).warnings
    assert any(f"longest is {days} days" in text for text in warnings) == should_warn
    assert len(warnings) == should_warn


@pytest.mark.parametrize(
    ("factor", "expected"), [(1.24, None), (1.30, "+30.0%"), (0.50, "-50.0%")]
)
def test_extreme_move_is_reported_but_kept(prices, factor, expected):
    flat = prices.assign(open=100.0, high=100.0, low=100.0, close=100.0)
    flat.iloc[5:, :4] = 100.0 * factor
    result = check_prices(flat, REQUESTED)
    assert len(result.prices) == 10
    if expected is None:
        assert result.warnings == []
    else:
        assert f"{expected} on 2024-01-08" in only_warning(flat)


@pytest.mark.parametrize(
    ("column", "value"),
    [("open", NAN), ("open", 0), ("high", 90), ("low", 110)],
)
def test_inconsistent_prices_are_reported_but_kept(prices, column, value):
    prices.loc["2024-01-03", column] = value
    assert "1 day with missing or inconsistent" in only_warning(prices)
    assert len(check_prices(prices, REQUESTED).prices) == 10


def test_rounding_differences_are_ignored(prices):
    prices["high"] = prices["close"] * (1 - 1e-7)
    assert check_prices(prices, REQUESTED).warnings == []


def test_window_longer_than_history_is_reported(prices):
    assert "11-day moving average" in only_warning(prices, windows=[5, 10, 11])


def test_long_lists_of_dates_are_shortened(prices):
    prices.loc[prices.index[:5], "open"] = NAN
    assert "2024-01-03 and 2 more" in only_warning(prices)


def test_checked_prices_are_accepted_by_every_metric(prices):
    prices.loc["2024-01-03", "close"] = NAN
    close = check_prices(prices, REQUESTED).prices["close"]
    assert annualized_volatility(daily_returns(close)) > 0
    assert max_drawdown(close).value == 0
    assert moving_average(close, 2).notna().sum() == 8
