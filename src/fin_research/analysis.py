"""Combines the individual metrics into one result.

The CSV files, charts and report all read from the same Analysis, so they
cannot disagree with each other. Like metrics.py, this module is pure.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from fin_research import metrics
from fin_research.quality import CheckedPrices
from fin_research.validation import DateRange


@dataclass(frozen=True)
class Analysis:
    """Everything that the output files need to know about one run."""

    ticker: str
    requested: DateRange
    retrieved_at: datetime
    periods_per_year: int
    windows: list[int]
    warnings: list[str]

    # One row per day: prices, daily_return, drawdown, and one ma_N per window.
    timeseries: pd.DataFrame
    period_return: float
    annualized_volatility: float
    max_drawdown: metrics.MaxDrawdown


def analyze(
    ticker: str,
    requested: DateRange,
    retrieved_at: datetime,
    checked: CheckedPrices,
    windows: Sequence[int],
    periods_per_year: int,
) -> Analysis:
    """Calculate every metric from prices that have passed the quality checks."""
    close = checked.prices["close"]
    returns = metrics.daily_returns(close)
    averages = [metrics.moving_average(close, window) for window in windows]

    return Analysis(
        ticker=ticker,
        requested=requested,
        retrieved_at=retrieved_at,
        periods_per_year=periods_per_year,
        windows=list(windows),
        warnings=checked.warnings,
        timeseries=pd.concat(
            [checked.prices, returns, metrics.drawdown_series(close), *averages],
            axis=1,
        ),
        period_return=float(close.iloc[-1] / close.iloc[0] - 1),
        annualized_volatility=metrics.annualized_volatility(returns, periods_per_year),
        max_drawdown=metrics.max_drawdown(close),
    )
