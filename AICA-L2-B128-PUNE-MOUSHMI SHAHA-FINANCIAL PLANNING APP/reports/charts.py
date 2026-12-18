"""Charts for the PDF reports: matplotlib (no Qt) rendered to PNG in memory."""
from __future__ import annotations

import io
from typing import Any

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

import config
from core.formatting import axis_amount

COLOURS = [config.NAVY, config.ORANGE, config.GREEN, config.GOLD, "#7B5EA7"]
CLASS_COLOURS = {"Equity": config.NAVY, "Debt": config.GREEN, "Hybrid": config.ORANGE,
                 "Gold": config.GOLD, "Other": "#7B5EA7"}


def _png(fig: Figure) -> io.BytesIO:
    FigureCanvasAgg(fig)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, facecolor="white")
    buf.seek(0)
    return buf


def _style(ax: Any, title: str) -> None:
    ax.set_title(title, color=config.NAVY, fontsize=10, fontweight="bold")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(labelsize=7.5)


def line_chart(x: list[float], series: dict[str, Any], title: str = "",
               xlabel: str = "Year", size: tuple[float, float] = (6.4, 3.2),
               dashed: tuple[str, ...] = ()) -> io.BytesIO:
    """*series* values are lists aligned with x, or (xs, ys) tuples."""
    fig = Figure(figsize=size)
    ax = fig.add_subplot(111)
    for idx, (name, data) in enumerate(series.items()):
        xs, ys = data if isinstance(data, tuple) else (x, data)
        style = "--" if name in dashed or name.lower().startswith(
            ("amount invested", "total invested", "goal amount", "goal target")) else "-"
        ax.plot(xs, ys, style, label=name, linewidth=1.8,
                color=COLOURS[idx % len(COLOURS)],
                marker="o" if len(xs) <= 15 else None, markersize=2.8)
    _style(ax, title)
    ax.set_xlabel(xlabel, fontsize=8)
    ax.yaxis.set_major_formatter(FuncFormatter(axis_amount))
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.grid(True, alpha=0.3)
    if series:
        ax.legend(fontsize=7.5, frameon=False)
    fig.tight_layout()
    return _png(fig)


def bar_chart(labels: list[str], values: list[float], title: str = "",
              line_value: float | None = None, line_label: str = "",
              size: tuple[float, float] = (6.4, 2.8)) -> io.BytesIO:
    fig = Figure(figsize=(size[0], max(size[1], 0.45 * len(labels) + 1.0)))
    ax = fig.add_subplot(111)
    y = list(range(len(labels)))
    bars = ax.barh(y, values, color=config.NAVY, height=0.55)
    ax.set_yticks(y, [l if len(l) <= 28 else l[:26] + "…" for l in labels], fontsize=7.5)
    ax.invert_yaxis()
    for b, v in zip(bars, values):
        ax.text(b.get_width(), b.get_y() + b.get_height() / 2, " " + axis_amount(v),
                va="center", fontsize=7, color=config.NAVY)
    if line_value is not None:
        ax.axvline(line_value, color=config.ORANGE, linewidth=1.8, linestyle="--",
                   label=line_label)
        ax.legend(fontsize=7.5, frameon=False, loc="upper center",
                  bbox_to_anchor=(0.5, -0.12), ncol=2)
    top = max(list(values) + [line_value or 0, 1])
    ax.set_xlim(0, top * 1.12)
    ax.xaxis.set_major_formatter(FuncFormatter(axis_amount))
    ax.grid(True, axis="x", alpha=0.3)
    _style(ax, title)
    fig.tight_layout()
    return _png(fig)


def pie_chart(labels: list[str], values: list[float], title: str = "",
              size: tuple[float, float] = (3.6, 3.2)) -> io.BytesIO | None:
    pairs = [(l, v) for l, v in zip(labels, values) if v > 0]
    if not pairs:
        return None
    fig = Figure(figsize=size)
    ax = fig.add_subplot(111)
    ls, vs = zip(*pairs)
    total = sum(vs)
    ax.pie(vs, labels=[f"{l}\n{v / total * 100:.0f}%" for l, v in pairs],
           colors=[CLASS_COLOURS.get(l, "#8A96A8") for l in ls], startangle=90,
           counterclock=False, wedgeprops={"width": 0.42, "edgecolor": "white"},
           textprops={"fontsize": 8})
    ax.set_title(title, color=config.NAVY, fontsize=10, fontweight="bold", pad=12)
    ax.axis("equal")
    fig.tight_layout()
    return _png(fig)
