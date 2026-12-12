"""Tests for the whole command, including export. Only the download is faked."""

import csv
import re
from datetime import datetime, timezone

import pandas as pd
import pytest

from fin_research import cli
from fin_research.data import PriceHistory
from fin_research.errors import TickerNotFoundError

DATES = ["--start", "2024-01-01", "--end", "2024-01-04"]


@pytest.fixture
def fake_download(monkeypatch):
    """Replace the download with the hand-calculated example. Record requests."""
    requests = []

    def fetch(ticker, dates):
        requests.append((ticker, dates))
        close = [100, 110, 99, 108.9]
        index = pd.date_range("2024-01-01", periods=4, name="date")
        prices = pd.DataFrame(
            {"open": close, "high": close, "low": close, "close": close, "volume": 10},
            index=index,
        )
        return PriceHistory(ticker, prices, datetime(2024, 2, 1, tzinfo=timezone.utc))

    monkeypatch.setattr(cli, "fetch_prices", fetch)
    return requests


def read_csv(path):
    """Read with the standard library, so pandas does not check its own work."""
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def test_run_writes_every_file(fake_download, tmp_path, capsys):
    code = cli.main(["test", *DATES, "--ma", "2", "--output", str(tmp_path)])
    assert code == 0

    folder = tmp_path / "TEST_2024-01-01_2024-01-04"
    rows = read_csv(folder / "timeseries.csv")
    assert list(rows[0]) == [
        "date", "open", "high", "low", "close", "volume",
        "daily_return", "drawdown", "ma_2",
    ]
    assert [row["date"] for row in rows] == [f"2024-01-0{n}" for n in (1, 2, 3, 4)]
    assert rows[0]["daily_return"] == rows[0]["ma_2"] == ""
    assert float(rows[2]["daily_return"]) == pytest.approx(-0.10)
    assert float(rows[3]["drawdown"]) == pytest.approx(-0.01)
    assert float(rows[3]["ma_2"]) == pytest.approx(103.95)

    assert sorted(path.name for path in folder.iterdir()) == [
        "drawdown.png", "price.png", "report.md",
        "returns.png", "summary.csv", "timeseries.csv",
    ]
    (summary,) = read_csv(folder / "summary.csv")
    assert summary["ticker"] == "TEST"
    assert summary["trading_days"] == "4"
    assert float(summary["period_return"]) == pytest.approx(0.089)
    assert float(summary["annualized_volatility"]) == pytest.approx(1.83303, abs=1e-5)
    assert float(summary["max_drawdown"]) == pytest.approx(-0.10)
    assert summary["drawdown_peak_date"] == "2024-01-02"
    assert summary["drawdown_trough_date"] == "2024-01-03"
    assert summary["retrieved_at"] == "2024-02-01T00:00:00+00:00"
    assert summary["warnings"] == ""

    output = capsys.readouterr()
    assert "183.3%" in output.out
    assert output.err == ""


def test_warnings_reach_the_screen_and_the_summary(fake_download, tmp_path, capsys):
    assert cli.main(["TEST", *DATES, "--ma", "50", "--output", str(tmp_path)]) == 0
    assert "Warning: The 50-day" in capsys.readouterr().err
    (summary,) = read_csv(tmp_path / "TEST_2024-01-01_2024-01-04" / "summary.csv")
    assert "The 50-day moving average is blank" in summary["warnings"]
    report = (tmp_path / "TEST_2024-01-01_2024-01-04" / "report.md").read_text()
    assert "- The 50-day moving average is blank" in report


def test_report_agrees_with_the_results(fake_download, tmp_path):
    options = ["--ma", "2", "--periods-per-year", "365", "--output", str(tmp_path)]
    cli.main(["TEST", *DATES, *options])
    folder = tmp_path / "TEST_2024-01-01_2024-01-04"
    report = (folder / "report.md").read_text()
    assert "| Return over the period | +8.9% |" in report
    assert "| Annualized volatility | 220.6% |" in report  # 11.547% x sqrt(365)
    assert "square root of 365" in report
    assert "-10.0%, from 2024-01-02 to 2024-01-03" in report
    assert "retrieved 2024-02-01 00:00 UTC" in report
    assert "None of the automatic checks found a problem." in report
    images = re.findall(r"\]\((.+?\.png)\)", report)
    assert len(images) == 3
    assert all((folder / image).exists() for image in images)


def test_periods_per_year_is_used(fake_download, tmp_path):
    options = ["--periods-per-year", "1", "--ma", "--output", str(tmp_path)]
    assert cli.main(["TEST", *DATES, *options]) == 0
    (summary,) = read_csv(tmp_path / "TEST_2024-01-01_2024-01-04" / "summary.csv")
    assert float(summary["annualized_volatility"]) == pytest.approx(0.11547, abs=1e-5)


def test_default_start_is_five_years_before_the_end(fake_download, tmp_path):
    cli.main(["TEST", "--end", "2024-02-29", "--output", str(tmp_path)])
    ((_, dates),) = fake_download
    assert dates.start.isoformat() == "2019-02-28"


@pytest.mark.parametrize(
    "arguments",
    [
        ["A B"],
        ["TEST", "--start", "2024-13-01"],
        ["TEST", "--start", "2024-01-05", "--end", "2024-01-01"],
        ["TEST", "--end", "2999-01-01"],
        ["TEST", "--ma", "0"],
        ["TEST", "--periods-per-year", "0"],
    ],
)
def test_bad_input_stops_before_the_download(
    fake_download, tmp_path, capsys, arguments
):
    assert cli.main([*arguments, "--output", str(tmp_path)]) == 2
    assert capsys.readouterr().err.startswith("Error: ")
    assert fake_download == []
    assert list(tmp_path.iterdir()) == []


def test_download_failure_is_reported(monkeypatch, tmp_path, capsys):
    def fail(ticker, dates):
        raise TickerNotFoundError("no such ticker")

    monkeypatch.setattr(cli, "fetch_prices", fail)
    assert cli.main(["TEST", "--output", str(tmp_path)]) == 1
    assert capsys.readouterr().err == "Error: no such ticker\n"


def test_unusable_output_folder_is_reported(fake_download, tmp_path, capsys):
    blocker = tmp_path / "file"
    blocker.write_text("not a folder")
    assert cli.main(["TEST", *DATES, "--output", str(blocker)]) == 1
    assert "Could not create" in capsys.readouterr().err


def test_unwritable_file_is_reported(fake_download, tmp_path, capsys):
    (tmp_path / "TEST_2024-01-01_2024-01-04" / "summary.csv").mkdir(parents=True)
    assert cli.main(["TEST", *DATES, "--output", str(tmp_path)]) == 1
    assert "Could not write" in capsys.readouterr().err
