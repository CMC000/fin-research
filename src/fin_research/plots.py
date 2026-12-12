"""Builds the charts and saves them as PNG files.

Each build function returns a Figure without saving it, so tests can inspect
what was drawn. We use Figure directly, not pyplot: pyplot keeps figures in
hidden global state and may try to open a window.
"""

from pathlib import Path

import pandas as pd
from matplotlib.axes import Axes
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter, DayLocator
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator, PercentFormatter

from fin_research.analysis import Analysis
from fin_research.errors import ExportError

# The order was checked for colour-blind separation between neighbours. The
# first is for prices, the rest for averages (validation allows at most four).
_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
_TEXT = "#191919"
_MUTED_TEXT = "#666666"
_GRID = "#e6e6e6"

# On a linear axis, a price that grew tenfold flattens its early history.
_LOG_SCALE_RATIO = 10


def write_charts(analysis: Analysis, folder: Path) -> list[Path]:
    """Save price.png, drawdown.png and returns.png, and return their paths."""
    figures = {
        "price.png": build_price_chart(analysis),
        "drawdown.png": build_drawdown_chart(analysis),
        "returns.png": build_returns_chart(analysis),
    }
    paths = []
    for name, figure in figures.items():
        path = folder / name
        try:
            figure.savefig(path, dpi=150)
        except OSError as error:
            raise ExportError(f"Could not write '{path}': {error.strerror}.") from error
        paths.append(path)
    return paths


def build_price_chart(analysis: Analysis) -> Figure:
    """Draw the adjusted close with its moving averages."""
    data = analysis.timeseries
    close = data["close"]
    use_log = close.max() / close.min() >= _LOG_SCALE_RATIO

    description = "Daily adjusted close"
    if use_log:
        description += ", log scale (equal distances are equal percentage changes)"
    figure, axes = _new_chart(analysis, "price", description)

    axes.plot(data.index, close, color=_COLORS[0], linewidth=1.3, label="Close")
    for window, color in zip(analysis.windows, _COLORS[1:]):
        average = data[f"ma_{window}"]
        if average.notna().any():  # Too little history was already warned about.
            label = f"{window}-day average"
            axes.plot(data.index, average, color=color, linewidth=2, label=label)

    if use_log:
        axes.set_yscale("log")
        axes.yaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
        axes.yaxis.set_minor_locator(NullLocator())
    axes.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:,.10g}"))
    if len(axes.lines) > 1:
        axes.legend(frameon=False, labelcolor=_TEXT, loc="upper left")
    return figure


def build_drawdown_chart(analysis: Analysis) -> Figure:
    """Draw how far the price was below its earlier peak, marking the worst day."""
    drawdown = analysis.timeseries["drawdown"]
    figure, axes = _new_chart(
        analysis, "drawdown", "Fall from the highest adjusted close so far"
    )
    axes.fill_between(drawdown.index, drawdown, 0, color=_COLORS[0], alpha=0.1, lw=0)
    axes.plot(drawdown.index, drawdown, color=_COLORS[0], linewidth=1.3)
    axes.yaxis.set_major_formatter(PercentFormatter(xmax=1))

    worst = analysis.max_drawdown
    if worst.trough_date is None:
        axes.set_ylim(-0.01, 0.001)  # Never fell: show a flat line at zero.
    else:
        axes.set_ylim(worst.value * 1.18, 0)  # Leaves room for the label.
        _label_point(axes, worst.trough_date, worst.value, above=False)
    return figure


def build_returns_chart(analysis: Analysis) -> Figure:
    """Draw each daily return, marking the best and worst days."""
    returns = analysis.timeseries["daily_return"].dropna()
    figure, axes = _new_chart(
        analysis, "daily returns", "Change in adjusted close from the previous session"
    )
    axes.vlines(returns.index, 0, returns, color=_COLORS[0], linewidth=0.9)
    axes.axhline(0, color=_MUTED_TEXT, linewidth=0.8)
    axes.yaxis.set_major_formatter(PercentFormatter(xmax=1))
    axes.margins(y=0.14)
    if returns.max() > 0:
        _label_point(axes, returns.idxmax(), returns.max(), above=True)
    if returns.min() < 0:
        _label_point(axes, returns.idxmin(), returns.min(), above=False)
    return figure


def _new_chart(analysis: Analysis, subject: str, description: str) -> tuple[Figure, Axes]:
    """Create an empty chart with the shared titles, axes and source note."""
    figure = Figure(figsize=(10, 5.5), layout="constrained", facecolor="white")
    axes = figure.subplots()
    dates = analysis.timeseries.index

    figure.suptitle(
        f"{analysis.ticker} {subject}, {dates[0]:%Y-%m-%d} to {dates[-1]:%Y-%m-%d}",
        x=0.01, ha="left", fontsize=14, fontweight="bold", color=_TEXT,
    )
    axes.set_title(description, loc="left", fontsize=10, color=_MUTED_TEXT)
    figure.supxlabel(
        f"Source: Yahoo Finance via yfinance, retrieved {analysis.retrieved_at:%Y-%m-%d}",
        x=0.01, ha="left", fontsize=8, color=_MUTED_TEXT,
    )

    # For a few days, the automatic choice would add clock times to daily data.
    is_short = (dates[-1] - dates[0]).days <= 7
    locator = DayLocator() if is_short else AutoDateLocator()
    axes.xaxis.set_major_locator(locator)
    axes.xaxis.set_major_formatter(ConciseDateFormatter(locator))
    axes.margins(x=0.01)
    axes.grid(axis="y", color=_GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    axes.tick_params(colors=_MUTED_TEXT, length=0)
    axes.spines[:].set_visible(False)
    return figure, axes


def _label_point(axes: Axes, day: pd.Timestamp, value: float, above: bool) -> None:
    """Mark one point with a dot, its value and its date."""
    axes.plot(
        [day], [value], "o", markersize=7, color=_COLORS[0],
        markeredgecolor="white", markeredgewidth=1.5,
    )
    # Near the left or right edge, extend the text inwards so it is not cut off.
    first, last = axes.dataLim.intervalx
    position = (axes.convert_xunits(day) - first) / ((last - first) or 1)
    alignment = "left" if position < 0.1 else "right" if position > 0.9 else "center"
    axes.annotate(
        f"{value:+.1%} on {day:%Y-%m-%d}",
        (day, value),
        xytext=(0, 8 if above else -8),
        textcoords="offset points",
        ha=alignment,
        va="bottom" if above else "top",
        fontsize=9,
        color=_TEXT,
    )
