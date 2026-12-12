from datetime import date, datetime, timezone

import pytest

from fin_research.errors import InvalidInputError
from fin_research.validation import (
    DateRange,
    last_complete_date,
    normalize_ticker,
    parse_date,
    validate_date_range,
    validate_periods_per_year,
    validate_windows,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (" aapl ", "AAPL"),
        ("brk-b", "BRK-B"),
        ("7203.T", "7203.T"),
        ("^GSPC", "^GSPC"),
        ("BTC-USD", "BTC-USD"),
        ("EURUSD=X", "EURUSD=X"),
    ],
)
def test_valid_tickers(text, expected):
    assert normalize_ticker(text) == expected


@pytest.mark.parametrize(
    "text", ["", "   ", "AAPL MSFT", "../etc", "A/B", "-AAPL", "A" * 21, "AAPL\nX"]
)
def test_invalid_tickers(text):
    with pytest.raises(InvalidInputError, match="not a valid ticker"):
        normalize_ticker(text)


def test_isin_is_rejected():
    with pytest.raises(InvalidInputError, match="ISIN"):
        normalize_ticker("US0378331005")


def test_parse_date():
    assert parse_date("2024-02-29") == date(2024, 2, 29)


@pytest.mark.parametrize("text", ["", "2023-02-29", "01/31/2024", "20240131", "soon"])
def test_invalid_dates(text):
    with pytest.raises(InvalidInputError, match="YYYY-MM-DD"):
        parse_date(text)


@pytest.mark.parametrize(
    ("utc_hour", "expected"),
    [
        (4, date(2024, 1, 8)),  # 23:00 on Jan 9 in New York
        (6, date(2024, 1, 9)),  # 01:00 on Jan 10 in New York
    ],
)
def test_last_complete_date_uses_new_york_time(utc_hour, expected):
    now = datetime(2024, 1, 10, utc_hour, tzinfo=timezone.utc)
    assert last_complete_date(now) == expected


def test_valid_range_may_end_on_the_latest_date():
    start, end = date(2024, 1, 1), date(2024, 1, 31)
    assert validate_date_range(start, end, latest=end) == DateRange(start, end)


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        (date(2024, 2, 1), date(2024, 1, 1), "before"),
        (date(2024, 1, 1), date(2024, 1, 1), "before"),
        (date(2024, 1, 1), date(2024, 3, 2), "too recent"),
    ],
    ids=["reversed", "same day", "future"],
)
def test_invalid_ranges(start, end, message):
    with pytest.raises(InvalidInputError, match=message):
        validate_date_range(start, end, latest=date(2024, 3, 1))


def test_windows_are_sorted_and_unique():
    assert validate_windows([200, 50, 50]) == [50, 200]
    assert validate_windows([]) == []


def test_zero_window_is_rejected():
    with pytest.raises(InvalidInputError, match="1 day"):
        validate_windows([50, 0])


def test_too_many_windows_are_rejected():
    assert len(validate_windows([5, 10, 20, 50])) == 4
    with pytest.raises(InvalidInputError, match="at most 4"):
        validate_windows([5, 10, 20, 50, 100])


def test_periods_per_year_limits():
    assert validate_periods_per_year(365) == 365
    for periods in (0, 367):
        with pytest.raises(InvalidInputError, match="between 1 and 366"):
            validate_periods_per_year(periods)
