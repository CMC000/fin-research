"""Price downloads. This is the only module that knows about yfinance.

It turns yfinance's output and errors into our own, so replacing the data
source should mean changing this file alone.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pandas as pd
import yfinance as yf
from yfinance.exceptions import (
    YFException,
    YFPricesMissingError,
    YFRateLimitError,
    YFTzMissingError,
)

from fin_research.errors import (
    DataSourceError,
    NoDataError,
    RateLimitError,
    TickerNotFoundError,
)
from fin_research.validation import DateRange

PRICE_COLUMNS = ["open", "high", "low", "close", "volume"]


@dataclass(frozen=True)
class PriceHistory:
    """Downloaded daily prices and where they came from.

    `prices` has one row per trading day and the columns in PRICE_COLUMNS. All
    prices are adjusted for splits and dividends. Rows may contain missing
    values: finding and reporting them is the job of the quality checks.
    """

    ticker: str
    prices: pd.DataFrame
    retrieved_at: datetime


def fetch_prices(ticker: str, dates: DateRange) -> PriceHistory:
    """Download daily adjusted prices, including both the start and end dates.

    Expects input already checked by the validation module.
    Raises a DataSourceError, or one of its subclasses, if the download fails.
    """
    # By default yfinance logs many failures and returns an empty table.
    # We want the exception, so that we can say what went wrong.
    yf.config.debug.hide_exceptions = False

    try:
        raw = yf.Ticker(ticker).history(
            start=dates.start.isoformat(),
            # yfinance excludes its end date, so ask for one day more.
            end=(dates.end + timedelta(days=1)).isoformat(),
            interval="1d",
            auto_adjust=True,
            actions=False,
            keepna=True,
        )
    except (YFException, OSError) as error:
        # OSError is the base class of the HTTP library's network errors.
        raise _translate_error(error, ticker, dates) from error

    if raw.empty:
        raise _no_data(ticker, dates)
    return PriceHistory(ticker, _standardize(raw), datetime.now(timezone.utc))


def _standardize(raw: pd.DataFrame) -> pd.DataFrame:
    """Use our column names, and plain dates without times or timezones."""
    prices = raw.rename(columns=str.lower)
    missing = [name for name in PRICE_COLUMNS if name not in prices.columns]
    if missing:
        raise DataSourceError(
            f"Yahoo Finance's response is missing columns: {', '.join(missing)}."
        )
    prices = prices[PRICE_COLUMNS]
    # Remove the timezone without converting. Converting Tokyo midnight to UTC,
    # for example, would move every price to the previous day.
    prices.index = prices.index.tz_localize(None).normalize().rename("date")
    return prices


def _translate_error(
    error: Exception, ticker: str, dates: DateRange
) -> DataSourceError:
    """Choose the error of ours that best describes a yfinance failure."""
    # Status 0 means that no reply arrived, so treat it as having no status.
    status = getattr(getattr(error, "response", None), "status_code", None) or None

    if isinstance(error, YFRateLimitError) or status == 429:
        return RateLimitError(
            "Yahoo Finance is limiting requests. Wait a few minutes and try again."
        )
    # An unknown ticker can appear as either of these.
    if isinstance(error, YFTzMissingError) or status == 404:
        hint = ""
        if "." in ticker:
            hint = f" US share classes use a hyphen: try {ticker.replace('.', '-')}."
        return TickerNotFoundError(f"Yahoo Finance has no data for '{ticker}'.{hint}")
    if isinstance(error, YFPricesMissingError):
        return _no_data(ticker, dates)
    if status is not None:
        return DataSourceError(f"Yahoo Finance returned an error (HTTP {status}).")
    if isinstance(error, OSError):
        return DataSourceError(
            "Could not reach Yahoo Finance. Check your internet connection."
        )
    return DataSourceError(f"Yahoo Finance request failed: {error}")


def _no_data(ticker: str, dates: DateRange) -> NoDataError:
    return NoDataError(
        f"No prices for '{ticker}' from {dates.start} to {dates.end}. The market may "
        "have been closed, or the ticker may not have been trading."
    )
