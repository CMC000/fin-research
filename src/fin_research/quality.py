"""Checks on downloaded prices, made before any metric is calculated.

Problems fall into two groups:

* Unusable data stops the analysis with a DataQualityError.
* Suspicious data produces a warning and is kept, because it may be real.
  A 50% one-day fall could be a data error or could be a genuine crash.

Prices are never filled in or corrected. The only change ever made is removing
rows that have no closing price, and that is always reported.
"""

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from fin_research.errors import DataQualityError
from fin_research.validation import DateRange

# Volatility needs 2 returns, and 2 returns need 3 prices.
MIN_ROWS = 3

# US market closures rarely leave more than 5 days between sessions. Long
# holidays elsewhere, such as Lunar New Year in China, can trigger a warning.
MAX_GAP_DAYS = 7

# A judgement call: rare for large companies, more common for small ones.
EXTREME_MOVE = 0.25

# Allows for rounding when comparing open, high, low and close.
_TOLERANCE = 1e-4

# The most dates to list in one warning.
_MAX_EXAMPLES = 3


@dataclass(frozen=True)
class CheckedPrices:
    """Prices that are safe to analyse, with warnings the user should see."""

    prices: pd.DataFrame
    warnings: list[str]


def check_prices(
    prices: pd.DataFrame, requested: DateRange, windows: Iterable[int] = ()
) -> CheckedPrices:
    """Check a price table from the data module and return a usable copy.

    Raises DataQualityError if the prices cannot be analysed.
    """
    _check_dates(prices.index)

    has_close = prices["close"].notna()
    removed = prices.index[~has_close]
    usable = prices[has_close].copy()
    _check_usable(usable)

    warnings = []
    if len(removed):
        warnings.append(
            f"Removed {_count(len(removed), 'row')} with no closing price: "
            f"{_examples(removed)}. The next return spans more than one session."
        )
    warnings += _coverage_warnings(usable.index, requested)
    warnings += _gap_warnings(usable.index)
    warnings += _extreme_move_warnings(usable["close"])
    warnings += _inconsistent_price_warnings(usable)
    warnings += [
        f"The {window}-day moving average is blank: "
        f"only {len(usable)} days of prices are available."
        for window in windows
        if window > len(usable)
    ]
    return CheckedPrices(usable, warnings)


# --- Problems that stop the analysis ---------------------------------------


def _check_dates(index: pd.DatetimeIndex) -> None:
    if index.hasnans:
        raise DataQualityError("Some prices have no date.")
    repeated = index[index.duplicated()].unique()
    if len(repeated):
        raise DataQualityError(
            f"{_count(len(repeated), 'date')} appeared more than once: "
            f"{_examples(repeated)}."
        )
    if not index.is_monotonic_increasing:
        raise DataQualityError("Prices are not in date order.")


def _check_usable(prices: pd.DataFrame) -> None:
    if len(prices) < MIN_ROWS:
        raise DataQualityError(
            f"Only {_count(len(prices), 'day')} of usable prices. At least "
            f"{MIN_ROWS} are needed, so try a longer date range."
        )
    close = prices["close"]
    invalid = prices.index[(close <= 0) | ~np.isfinite(close)]
    if len(invalid):
        raise DataQualityError(
            f"Found {_count(len(invalid), 'closing price')} that cannot be used, "
            f"on {_examples(invalid)}. Percentage returns need positive prices."
        )


# --- Problems that produce a warning ----------------------------------------


def _coverage_warnings(index: pd.DatetimeIndex, requested: DateRange) -> list[str]:
    """Warn if the data starts late or ends early, allowing for holidays."""
    allowance = pd.Timedelta(days=MAX_GAP_DAYS)
    warnings = []
    if index[0] - pd.Timestamp(requested.start) > allowance:
        warnings.append(
            f"Prices start on {index[0]:%Y-%m-%d}, later than the requested "
            f"{requested.start}."
        )
    if pd.Timestamp(requested.end) - index[-1] > allowance:
        warnings.append(
            f"Prices end on {index[-1]:%Y-%m-%d}, earlier than the requested "
            f"{requested.end}."
        )
    return warnings


def _gap_warnings(index: pd.DatetimeIndex) -> list[str]:
    days = pd.Series(index, index=index).diff().dt.days
    gaps = days[days > MAX_GAP_DAYS]
    if gaps.empty:
        return []
    return [
        f"{_count(len(gaps), 'gap')} of more than {MAX_GAP_DAYS} days between "
        f"prices. The longest is {int(gaps.max())} days, ending "
        f"{gaps.idxmax():%Y-%m-%d}."
    ]


def _extreme_move_warnings(close: pd.Series) -> list[str]:
    returns = close / close.shift(1) - 1
    extreme = returns[returns.abs() > EXTREME_MOVE]
    if extreme.empty:
        return []
    largest = extreme.abs().idxmax()
    return [
        f"{_count(len(extreme), 'daily move')} larger than {EXTREME_MOVE:.0%}. "
        f"The largest is {extreme[largest]:+.1%} on {largest:%Y-%m-%d}. "
        "Check whether it was real or a data error."
    ]


def _inconsistent_price_warnings(prices: pd.DataFrame) -> list[str]:
    """Warn where open, high and low are missing or contradict the close.

    The metrics use only the close, so these rows are kept.
    """
    others = prices[["open", "high", "low"]]
    highest = prices[["open", "low", "close"]].max(axis=1)
    lowest = prices[["open", "high", "close"]].min(axis=1)
    bad = (
        others.isna().any(axis=1)
        | (others <= 0).any(axis=1)
        | (prices["high"] < highest * (1 - _TOLERANCE))
        | (prices["low"] > lowest * (1 + _TOLERANCE))
    )
    if not bad.any():
        return []
    dates = prices.index[bad]
    return [
        f"{_count(len(dates), 'day')} with missing or inconsistent open, high or "
        f"low prices: {_examples(dates)}. Metrics use only the close."
    ]


# --- Message helpers ----------------------------------------------------------


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _examples(dates: pd.DatetimeIndex) -> str:
    shown = ", ".join(f"{day:%Y-%m-%d}" for day in dates[:_MAX_EXAMPLES])
    extra = len(dates) - _MAX_EXAMPLES
    return f"{shown} and {extra} more" if extra > 0 else shown
