"""The fin-research command: reads arguments, runs each step, reports results."""

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pandas as pd

from fin_research import __version__
from fin_research.analysis import Analysis, analyze
from fin_research.data import fetch_prices
from fin_research.errors import FinResearchError, InvalidInputError
from fin_research.export import create_run_folder, write_csvs, write_report
from fin_research.metrics import TRADING_DAYS_PER_YEAR
from fin_research.plots import write_charts
from fin_research.quality import check_prices
from fin_research.validation import (
    last_complete_date,
    normalize_ticker,
    parse_date,
    validate_date_range,
    validate_periods_per_year,
    validate_windows,
)

DEFAULT_YEARS = 5

logger = logging.getLogger(__name__)


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code.

    0 means success, 1 means the analysis failed, and 2 means bad input (the
    same code argparse uses). Unexpected errors are bugs, so they are not caught.
    """
    options = _build_parser().parse_args(arguments)
    logging.basicConfig(
        level=logging.WARNING if options.verbose else logging.ERROR,
        format="%(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("fin_research").setLevel(
        logging.DEBUG if options.verbose else logging.ERROR
    )

    try:
        analysis, files = _run(options)
    except FinResearchError as error:
        logger.debug("Details of the error:", exc_info=True)
        print(f"Error: {error}", file=sys.stderr)
        return 2 if isinstance(error, InvalidInputError) else 1

    _print_results(analysis, files)
    return 0


def _run(options: argparse.Namespace) -> tuple[Analysis, list[Path]]:
    """Validate, download, check, analyse and export, in that order."""
    ticker = normalize_ticker(options.ticker)
    windows = validate_windows(options.ma)
    periods_per_year = validate_periods_per_year(options.periods_per_year)
    latest = last_complete_date()
    end = parse_date(options.end) if options.end else latest
    start = parse_date(options.start) if options.start else _years_before(end)
    dates = validate_date_range(start, end, latest)

    logger.debug("Downloading %s from %s to %s", ticker, dates.start, dates.end)
    history = fetch_prices(ticker, dates)

    logger.debug("Checking %d rows", len(history.prices))
    checked = check_prices(history.prices, dates, windows)

    logger.debug("Analysing %d rows", len(checked.prices))
    analysis = analyze(
        ticker, dates, history.retrieved_at, checked, windows, periods_per_year
    )

    folder = create_run_folder(options.output, analysis)
    logger.debug("Writing results to %s", folder)
    files = [
        *write_csvs(analysis, folder),
        *write_charts(analysis, folder),
        write_report(analysis, folder),
    ]
    return analysis, files


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fin-research",
        description="Download a ticker's daily prices and measure return and risk.",
        epilog="Example: fin-research AAPL --start 2020-01-01 --end 2024-12-31",
    )
    parser.add_argument("ticker", help="Yahoo Finance symbol, such as AAPL or BRK-B")
    parser.add_argument(
        "--start",
        metavar="YYYY-MM-DD",
        help=f"first day to include (default: {DEFAULT_YEARS} years before the end)",
    )
    parser.add_argument(
        "--end",
        metavar="YYYY-MM-DD",
        help="last day to include (default: yesterday)",
    )
    parser.add_argument(
        "--ma",
        metavar="DAYS",
        type=int,
        nargs="*",
        default=[50, 200],
        help="moving-average lengths (default: 50 200)",
    )
    parser.add_argument(
        "--periods-per-year",
        metavar="N",
        type=int,
        default=TRADING_DAYS_PER_YEAR,
        help="trading days per year for volatility (default: %(default)s; "
        "use 365 for crypto)",
    )
    parser.add_argument(
        "--output",
        metavar="FOLDER",
        type=Path,
        default=Path("output"),
        help="where to save results (default: ./output)",
    )
    parser.add_argument(
        "--verbose", action="store_true", help="show each step and full error details"
    )
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def _years_before(end: date) -> date:
    # DateOffset turns Feb 29 into Feb 28 when the earlier year has no Feb 29.
    return (pd.Timestamp(end) - pd.DateOffset(years=DEFAULT_YEARS)).date()


def _print_results(analysis: Analysis, files: list[Path]) -> None:
    dates = analysis.timeseries.index
    worst = analysis.max_drawdown
    fall = f"{worst.value:.1%}"
    if worst.peak_date is not None:
        fall += f" ({worst.peak_date:%Y-%m-%d} to {worst.trough_date:%Y-%m-%d})"

    print(f"{analysis.ticker}, {dates[0]:%Y-%m-%d} to {dates[-1]:%Y-%m-%d}")
    print(f"  Trading days           {len(dates)}")
    print(f"  Return over period     {analysis.period_return:+,.1%}")
    print(f"  Annualized volatility  {analysis.annualized_volatility:.1%}")
    print(f"  Maximum drawdown       {fall}")
    print("Saved:")
    for path in files:
        print(f"  {path}")
    # Standard error keeps warnings visible when the output is redirected.
    for warning in analysis.warnings:
        print(f"Warning: {warning}", file=sys.stderr)
