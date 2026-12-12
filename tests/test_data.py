"""Tests for data.py. Offline tests replace yfinance with a fake.

The fake copies the table layout and error types that yfinance 1.8.0 was seen
to produce. Only the "network" tests can notice if the real service changes.
"""

from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest
from curl_cffi.requests.exceptions import ConnectionError as CurlConnectionError
from curl_cffi.requests.exceptions import HTTPError
from yfinance.exceptions import (
    YFException,
    YFPricesMissingError,
    YFRateLimitError,
    YFTzMissingError,
)

from fin_research import data
from fin_research.data import PRICE_COLUMNS, fetch_prices
from fin_research.errors import (
    DataSourceError,
    NoDataError,
    RateLimitError,
    TickerNotFoundError,
)
from fin_research.validation import DateRange

DATES = DateRange(date(2024, 1, 4), date(2024, 1, 5))


def raw_table(timezone="America/New_York"):
    """Invented prices in yfinance's layout."""
    index = pd.DatetimeIndex(["2024-01-04", "2024-01-05"], tz=timezone, name="Date")
    return pd.DataFrame(
        {
            "Open": [10.0, 11.0],
            "High": [12.0, 13.0],
            "Low": [9.0, 10.0],
            "Close": [11.0, float("nan")],
            "Volume": [100, 200],
        },
        index=index,
    )


@pytest.fixture
def fake_yahoo(monkeypatch):
    """Return a function that sets the fake result, and records the request."""
    request = {}

    def respond_with(result):
        def history(**options):
            request.update(options)
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(
            data.yf, "Ticker", lambda ticker: SimpleNamespace(history=history)
        )
        return request

    return respond_with


def http_error(status):
    return HTTPError("HTTP Error", response=SimpleNamespace(status_code=status))


def connection_error():
    # When offline, curl_cffi still attaches a response, with status 0.
    return CurlConnectionError("failed", response=SimpleNamespace(status_code=0))


def test_request_includes_end_date_and_explicit_options(fake_yahoo):
    request = fake_yahoo(raw_table())
    fetch_prices("TEST", DATES)
    assert request["start"] == "2024-01-04"
    assert request["end"] == "2024-01-06"  # One day later: yfinance excludes it.
    assert request["auto_adjust"] is True
    assert request["keepna"] is True


@pytest.mark.parametrize("timezone", ["America/New_York", "Asia/Tokyo", "UTC"])
def test_result_has_our_columns_and_exchange_dates(fake_yahoo, timezone):
    fake_yahoo(raw_table(timezone))
    history = fetch_prices("TEST", DATES)
    assert history.ticker == "TEST"
    assert history.retrieved_at.tzinfo is not None
    assert list(history.prices.columns) == PRICE_COLUMNS
    assert history.prices.index.tz is None
    assert history.prices.index.tolist() == [
        pd.Timestamp("2024-01-04"),
        pd.Timestamp("2024-01-05"),
    ]


def test_missing_prices_are_kept_for_the_quality_checks(fake_yahoo):
    fake_yahoo(raw_table())
    assert fetch_prices("TEST", DATES).prices["close"].isna().tolist() == [False, True]


@pytest.mark.parametrize(
    ("failure", "expected", "message"),
    [
        (YFTzMissingError("TEST"), TickerNotFoundError, "no data for 'TEST'"),
        (http_error(404), TickerNotFoundError, "no data for 'TEST'"),
        (YFPricesMissingError("TEST", ""), NoDataError, "2024-01-04 to 2024-01-05"),
        (pd.DataFrame(), NoDataError, "No prices"),
        (YFRateLimitError(), RateLimitError, "Wait"),
        (http_error(429), RateLimitError, "Wait"),
        (http_error(503), DataSourceError, "HTTP 503"),
        (connection_error(), DataSourceError, "internet connection"),
        (YFException("odd problem"), DataSourceError, "odd problem"),
        (raw_table().drop(columns="Close"), DataSourceError, "missing columns: close"),
    ],
    ids=[
        "no timezone", "404", "no prices", "empty", "rate limit", "429", "503",
        "offline", "other", "missing column",
    ],
)
def test_failures_become_clear_errors(fake_yahoo, failure, expected, message):
    fake_yahoo(failure)
    with pytest.raises(DataSourceError, match=message) as caught:
        fetch_prices("TEST", DATES)
    assert type(caught.value) is expected


def test_dotted_ticker_gets_a_hint(fake_yahoo):
    fake_yahoo(YFTzMissingError("BRK.B"))
    with pytest.raises(TickerNotFoundError, match="try BRK-B"):
        fetch_prices("BRK.B", DATES)


def test_bugs_are_not_disguised_as_data_errors(fake_yahoo):
    fake_yahoo(TypeError("a bug"))
    with pytest.raises(TypeError):
        fetch_prices("TEST", DATES)


# --- Live tests: run with `pytest -m network` -------------------------------


@pytest.mark.network
def test_live_download_returns_the_requested_days():
    # Tuesday to Friday, all trading days. Prices are not compared with fixed
    # values, because adjusted history changes after each new dividend.
    prices = fetch_prices("AAPL", DateRange(date(2024, 1, 2), date(2024, 1, 5))).prices
    assert [day.day for day in prices.index] == [2, 3, 4, 5]
    assert (prices["close"] > 0).all()


@pytest.mark.network
def test_live_unknown_ticker():
    with pytest.raises(TickerNotFoundError):
        fetch_prices("ZZZQQX", DATES)


@pytest.mark.network
def test_live_weekend_has_no_data():
    with pytest.raises(NoDataError):
        fetch_prices("AAPL", DateRange(date(2024, 1, 6), date(2024, 1, 7)))
