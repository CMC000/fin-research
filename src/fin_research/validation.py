"""Checks on user input, made before any network request."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fin_research.errors import InvalidInputError

# Covers forms such as AAPL, BRK-B, 7203.T, ^GSPC, BTC-USD and EURUSD=X.
# It excludes "/" because the ticker becomes part of an output folder name.
_TICKER_PATTERN = re.compile(r"\^?[A-Z0-9][A-Z0-9.=-]{0,19}")

# yfinance would treat this shape as an ISIN and look up a different symbol.
_ISIN_PATTERN = re.compile(r"[A-Z]{2}[A-Z0-9]{9}[0-9]")

# More lines than this make the price chart hard to read.
MAX_WINDOWS = 4


@dataclass(frozen=True)
class DateRange:
    """A range of calendar dates. Both ends are included."""

    start: date
    end: date


def normalize_ticker(text: str) -> str:
    """Return the ticker trimmed and in upper case.

    This checks the format only. Whether it exists is for the provider to say.
    """
    ticker = text.strip().upper()
    if not _TICKER_PATTERN.fullmatch(ticker):
        raise InvalidInputError(
            f"'{text}' is not a valid ticker. Examples: AAPL, BRK-B, ^GSPC."
        )
    if _ISIN_PATTERN.fullmatch(ticker):
        raise InvalidInputError(f"'{text}' looks like an ISIN. Use a ticker instead.")
    return ticker


def parse_date(text: str) -> date:
    """Convert YYYY-MM-DD text to a date, rejecting dates such as 2023-02-30."""
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise InvalidInputError(
            f"'{text}' is not a valid date. Use YYYY-MM-DD, such as 2024-01-31."
        ) from None


def last_complete_date(now: datetime | None = None) -> date:
    """Return yesterday's date in New York.

    Today's price may still be changing. New York is used instead of this
    computer's clock so that the answer does not depend on where you are: by
    midnight there, that day's session has closed on the world's major exchanges.

    `now` must include a timezone. Tests pass it in to control the clock.
    """
    new_york = ZoneInfo("America/New_York")
    current = now.astimezone(new_york) if now else datetime.now(new_york)
    return current.date() - timedelta(days=1)


def validate_date_range(start: date, end: date, latest: date) -> DateRange:
    """Check that start is before end, and end is no later than `latest`."""
    if start >= end:
        raise InvalidInputError(f"Start date {start} must be before end date {end}.")
    if end > latest:
        raise InvalidInputError(
            f"End date {end} is too recent. The last complete day is {latest}."
        )
    return DateRange(start, end)


def validate_windows(windows: Iterable[int]) -> list[int]:
    """Return moving-average windows sorted, with duplicates removed."""
    unique = sorted(set(windows))
    if unique and unique[0] < 1:
        raise InvalidInputError("Moving-average windows must be 1 day or longer.")
    if len(unique) > MAX_WINDOWS:
        raise InvalidInputError(f"Use at most {MAX_WINDOWS} moving averages.")
    return unique


def validate_periods_per_year(periods: int) -> int:
    """Check the number of trading days used to annualize volatility."""
    if not 1 <= periods <= 366:
        raise InvalidInputError("Periods per year must be between 1 and 366.")
    return periods
