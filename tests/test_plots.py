"""Tests for plots.py: check the data given to each chart, not its appearance.

Whether a chart is readable still has to be judged by looking at it.
"""

from datetime import date, datetime, timezone

import pandas as pd
import pytest
from matplotlib.image import imread

from fin_research.analysis import analyze
from fin_research.errors import ExportError
from fin_research.plots import (
    build_drawdown_chart,
    build_price_chart,
    build_returns_chart,
    write_charts,
)
from fin_research.quality import CheckedPrices
from fin_research.validation import DateRange


def make_analysis(*close, windows=(2,)):
    index = pd.date_range("2024-01-01", periods=len(close), name="date")
    prices = pd.DataFrame({"close": close}, index=index, dtype=float)
    return analyze(
        ticker="TEST",
        requested=DateRange(date(2024, 1, 1), date(2024, 1, 31)),
        retrieved_at=datetime(2024, 2, 1, tzinfo=timezone.utc),
        checked=CheckedPrices(prices, []),
        windows=windows,
        periods_per_year=252,
    )


@pytest.fixture
def analysis():
    return make_analysis(100, 110, 99, 108.9)


def axes_of(figure):
    (axes,) = figure.axes
    return axes


def labels(axes):
    return [text.get_text() for text in axes.texts]


def test_price_chart_shows_close_and_averages(analysis):
    axes = axes_of(build_price_chart(analysis))
    close, average = axes.lines
    assert list(close.get_ydata()) == [100, 110, 99, 108.9]
    assert list(average.get_ydata())[1:] == pytest.approx([105, 104.5, 103.95])
    legend = [text.get_text() for text in axes.get_legend().get_texts()]
    assert legend == ["Close", "2-day average"]
    assert axes.get_yscale() == "linear"


def test_average_without_enough_history_is_left_out():
    axes = axes_of(build_price_chart(make_analysis(100, 110, 99, windows=[50])))
    assert len(axes.lines) == 1
    assert axes.get_legend() is None


def test_log_scale_is_used_for_large_growth_and_disclosed():
    axes = axes_of(build_price_chart(make_analysis(1, 3, 10)))
    assert axes.get_yscale() == "log"
    assert "log scale" in axes.get_title(loc="left")


def test_drawdown_chart_marks_the_worst_day(analysis):
    axes = axes_of(build_drawdown_chart(analysis))
    assert list(axes.lines[0].get_ydata()) == pytest.approx([0, 0, -0.10, -0.01])
    assert labels(axes) == ["-10.0% on 2024-01-03"]


def test_returns_chart_marks_best_and_worst_days(analysis):
    axes = axes_of(build_returns_chart(analysis))
    ends = [segment[1][1] for segment in axes.collections[0].get_segments()]
    assert ends == pytest.approx([0.10, -0.10, 0.10])
    assert "-10.0% on 2024-01-03" in labels(axes)
    assert len(labels(axes)) == 2


@pytest.mark.parametrize(
    "close", [(50, 50, 50), (1, 2, 3), (3, 2, 1)], ids=["flat", "rising", "falling"]
)
def test_one_sided_prices_can_be_drawn(tmp_path, close):
    assert len(write_charts(make_analysis(*close), tmp_path)) == 3


def test_charts_are_saved_as_readable_images(analysis, tmp_path):
    paths = write_charts(analysis, tmp_path)
    assert [path.name for path in paths] == ["price.png", "drawdown.png", "returns.png"]
    for path in paths:
        assert imread(path).shape[:2] == (825, 1500)


def test_unwritable_chart_is_reported(analysis, tmp_path):
    (tmp_path / "price.png").mkdir()
    with pytest.raises(ExportError, match="Could not write"):
        write_charts(analysis, tmp_path)


def test_large_prices_are_written_in_full():
    figure = build_price_chart(make_analysis(96000, 98500, 97000, 96500))
    figure.draw_without_rendering()
    ticks = [label.get_text() for label in axes_of(figure).get_yticklabels()]
    assert "97,000" in ticks
    assert not any("e+" in tick for tick in ticks)


@pytest.mark.parametrize("days", [3, 5, 8, 12])
def test_short_ranges_show_dates_without_times(days):
    figure = build_price_chart(make_analysis(*range(100, 100 + days)))
    figure.draw_without_rendering()
    ticks = [label.get_text() for label in axes_of(figure).get_xticklabels()]
    assert ticks
    assert not any(":" in tick for tick in ticks)
