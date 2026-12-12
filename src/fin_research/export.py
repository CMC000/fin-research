"""Writes results to disk."""

from pathlib import Path

import pandas as pd

from fin_research.analysis import Analysis
from fin_research.errors import ExportError


def create_run_folder(base: Path, analysis: Analysis) -> Path:
    """Create and return the folder for this ticker and date range.

    Repeating a run reuses its folder, and replaces files of the same name.
    """
    dates = analysis.requested
    folder = base / f"{analysis.ticker}_{dates.start}_{dates.end}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ExportError(f"Could not create '{folder}': {error.strerror}.") from error
    return folder


def write_csvs(analysis: Analysis, folder: Path) -> list[Path]:
    """Write timeseries.csv and summary.csv, and return their paths.

    Values keep full precision: rounding is for display, not for stored data.
    Returns, volatility and drawdown are fractions, so 0.05 means 5%.
    """
    tables = {
        "timeseries.csv": analysis.timeseries.reset_index(),
        "summary.csv": _summary_table(analysis),
    }
    paths = []
    for name, table in tables.items():
        path = folder / name
        try:
            table.to_csv(path, index=False, date_format="%Y-%m-%d")
        except OSError as error:
            raise ExportError(f"Could not write '{path}': {error.strerror}.") from error
        paths.append(path)
    return paths


def write_report(analysis: Analysis, folder: Path) -> Path:
    """Write report.md: a readable summary that shows the charts beside it."""
    path = folder / "report.md"
    try:
        path.write_text(_report_text(analysis), encoding="utf-8")
    except OSError as error:
        raise ExportError(f"Could not write '{path}': {error.strerror}.") from error
    return path


def _report_text(analysis: Analysis) -> str:
    dates = analysis.timeseries.index
    worst = analysis.max_drawdown
    if worst.peak_date is None:
        fall = "None: the price never closed below an earlier close"
    else:
        fall = (
            f"{worst.value:.1%}, from {worst.peak_date:%Y-%m-%d} "
            f"to {worst.trough_date:%Y-%m-%d}"
        )
    warnings = "\n".join(f"- {text}" for text in analysis.warnings)
    if analysis.windows:
        lengths = ", ".join(f"{window}" for window in analysis.windows)
        averages = (
            "mean of the latest closes, blank until enough days exist.\n"
            f"  Lengths in trading days: {lengths}."
        )
    else:
        averages = "none requested."

    return f"""\
# {analysis.ticker}: {dates[0]:%Y-%m-%d} to {dates[-1]:%Y-%m-%d}

| Measure | Result |
|---|---|
| Trading days | {len(dates):,} |
| Return over the period | {analysis.period_return:+,.1%} |
| Annualized volatility | {analysis.annualized_volatility:.1%} |
| Maximum drawdown | {fall} |

## Data warnings

{warnings or "None of the automatic checks found a problem."}

## Charts

![Adjusted close and moving averages](price.png)

![Drawdown](drawdown.png)

![Daily returns](returns.png)

## How the figures were calculated

All figures use the daily close, adjusted for splits and dividends.

- **Return over the period:** last close / first close - 1. It is not annualized.
- **Daily return:** close / previous close - 1.
- **Annualized volatility:** sample standard deviation of daily returns, times the
  square root of {analysis.periods_per_year}.
- **Maximum drawdown:** the largest fall from a closing high to a later close.
- **Moving averages:** {averages}

## Source and limits

- Requested {analysis.requested.start} to {analysis.requested.end} from Yahoo Finance
  through yfinance, retrieved {analysis.retrieved_at:%Y-%m-%d %H:%M} UTC.
- Adjusted prices are recalculated after each new dividend, so a later download of
  the same dates can show different prices.
- Yahoo data is unofficial and may contain errors that the automatic checks miss.
- These figures describe the past. They are not a forecast or investment advice.
"""


def _summary_table(analysis: Analysis) -> pd.DataFrame:
    """Return one row holding the headline results and the settings behind them."""
    dates = analysis.timeseries.index
    worst = analysis.max_drawdown
    return pd.DataFrame(
        [
            {
                "ticker": analysis.ticker,
                "requested_start": analysis.requested.start.isoformat(),
                "requested_end": analysis.requested.end.isoformat(),
                "first_date": dates[0].date().isoformat(),
                "last_date": dates[-1].date().isoformat(),
                "trading_days": len(dates),
                "period_return": analysis.period_return,
                "annualized_volatility": analysis.annualized_volatility,
                "periods_per_year": analysis.periods_per_year,
                "max_drawdown": worst.value,
                "drawdown_peak_date": _iso_date(worst.peak_date),
                "drawdown_trough_date": _iso_date(worst.trough_date),
                "moving_averages": " ".join(str(w) for w in analysis.windows),
                "retrieved_at": analysis.retrieved_at.isoformat(timespec="seconds"),
                "warnings": " | ".join(analysis.warnings),
            }
        ]
    )


def _iso_date(timestamp: pd.Timestamp | None) -> str:
    return "" if timestamp is None else timestamp.date().isoformat()
