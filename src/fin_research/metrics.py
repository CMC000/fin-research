"""Return and risk calculations.

Every function here is pure: it takes a pandas Series, returns a new result,
and never touches the network, the disk, or its input. Prices are expected to
be adjusted closes in date order, one row per trading day.

Bad input raises an exception instead of producing a plausible wrong number.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


@dataclass(frozen=True)
class MaxDrawdown:
    """The largest peak-to-trough fall. Dates are None if prices never fell."""

    value: float  # Negative fraction: -0.25 means a 25% fall.
    peak_date: pd.Timestamp | None
    trough_date: pd.Timestamp | None


def daily_returns(prices: pd.Series) -> pd.Series:
    """Return simple returns: P_t / P_(t-1) - 1.

    The first value is NaN because there is no earlier price to compare with.
    Using zero instead would wrongly claim that the price did not move.
    """
    _check_prices(prices)
    return (prices / prices.shift(1) - 1).rename("daily_return")


def annualized_volatility(
    returns: pd.Series, periods_per_year: int = TRADING_DAYS_PER_YEAR
) -> float:
    """Return the sample standard deviation of returns, scaled to one year.

    Scaling by sqrt(periods_per_year) assumes returns are uncorrelated from day
    to day. That is the usual convention, but only an approximation.

    Expects the output of daily_returns: only the first value may be NaN.
    """
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    if returns.iloc[1:].isna().any():
        raise ValueError("returns contain missing values after the first row")

    observed = returns.dropna()
    if len(observed) < 2:
        raise ValueError("volatility needs at least 2 returns (3 prices)")
    if not np.isfinite(observed).all():
        raise ValueError("returns must be finite")

    # ddof=1 divides by n-1: we are estimating from a sample of returns.
    return float(observed.std(ddof=1) * np.sqrt(periods_per_year))


def drawdown_series(prices: pd.Series) -> pd.Series:
    """Return how far each price is below the highest price so far (0 or less)."""
    _check_prices(prices)
    return (prices / prices.cummax() - 1).rename("drawdown")


def max_drawdown(prices: pd.Series) -> MaxDrawdown:
    """Return the worst drawdown with the dates of its peak and trough.

    If the peak price occurred more than once, the latest date is used, since
    that is when the fall began. If two falls tie, the first one is reported.
    """
    drawdowns = drawdown_series(prices)
    value = float(drawdowns.min())
    if value == 0:
        return MaxDrawdown(value=0.0, peak_date=None, trough_date=None)

    trough_date = drawdowns.idxmin()
    before_trough = prices.loc[:trough_date]
    peak_date = before_trough[before_trough == before_trough.max()].index[-1]
    return MaxDrawdown(value=value, peak_date=peak_date, trough_date=trough_date)


def moving_average(prices: pd.Series, window: int) -> pd.Series:
    """Return the mean of the latest `window` prices, including the current one.

    Values are NaN until `window` prices exist, so a 50-day average is never
    quietly calculated from fewer than 50 days.
    """
    _check_prices(prices)
    if window < 1:
        raise ValueError("window must be at least 1")
    return prices.rolling(window, min_periods=window).mean().rename(f"ma_{window}")


def _check_prices(prices: pd.Series) -> None:
    """Raise ValueError if prices would give meaningless results."""
    if prices.empty:
        raise ValueError("prices are empty")
    if prices.isna().any():
        raise ValueError("prices contain missing values")
    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("prices must be positive, finite numbers")
    if not prices.index.is_unique or not prices.index.is_monotonic_increasing:
        raise ValueError("price dates must be unique and in ascending order")
