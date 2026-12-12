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
