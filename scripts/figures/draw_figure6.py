"""Render the independent Figure 6 candidates from verified, sealed results."""

import argparse
import json
from pathlib import Path
import sys

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.text import Text
from matplotlib.ticker import MaxNLocator
import numpy as np

from figure6_data import HORIZONS, ROOT, figure_source, load_figure_data

sys.path.insert(0, str(ROOT))
from src.plotting.visualization.paper_style import (
    JOURNAL_PROFILES, PUBLICATION_INK, SERIES_COLORS, ZERO_COLOR, apply_style_v2,
    figure_size, save_fig, tint,
)


HERE = Path(__file__).resolve().parent
PANEL_HEIGHT_MM = {"A": 91, "B": 164, "C": 164}
OUTCOME_STYLE = {
    "B": ("Fuel inflation", "fuel"),
    "C": ("Producer-price inflation (PPI)", "ppi"),
}
RULE = "#D9DCDD"
LAG_FILL = "#DFE2E4"
LAG_EDGE = "#656A6D"
DASH = (0, (3, 2.5))
KDE_GRID = 1025
KDE_TAIL_BANDWIDTHS = 4
RIDGE_HEIGHT = 0.58


def number(value):
    return f"{value:.4f}".replace("-", "−")


def add_header(fig, panel, label, note, profile):
    fig.text(0.027, 0.952, label, va="center", weight="bold", fontsize=10)
    fig.text(0.974, 0.952, note, ha="right", va="center", fontsize=8)


def add_legend(fig, handles, y):
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.067, y),
               ncol=len(handles), frameon=False, borderaxespad=0, borderpad=0.1,
               fontsize=8, handlelength=2.1, handletextpad=0.65, columnspacing=1.35)


def waterfall(rows, profile, stroke):
    fig = plt.figure(figsize=figure_size(journal_profile=profile,
                                        height=PANEL_HEIGHT_MM["A"] / 25.4))
    add_header(fig, "A", "Oil price and import unit value", f"N = {rows.N.iloc[0]}", profile)
    ax = fig.add_axes((0.166, 0.27, 0.795, 0.54))
    ax.spines[["top", "right", "bottom"]].set_visible(False)
    ax.grid(axis="y", color="#E8EBEC", lw=max(0.55, stroke))
    ax.set_axisbelow(True)

    x = np.array([0, 1, 2, 3, 4.35])
    values = rows.coefficient.to_numpy()
    running = rows.running_sum.to_numpy()[:4]
    width = 0.63
    accent = SERIES_COLORS["import"]
    ax.axhline(0, color=ZERO_COLOR, lw=max(0.8, stroke), zorder=2)
    benchmark = ax.axhline(1, color=ZERO_COLOR, lw=max(0.8, stroke), ls=DASH,
                           label="Unit benchmark (= 1)", zorder=2)
    for i, height in enumerate(running):
        ax.plot([x[i] + width / 2, x[i + 1] - width / 2], [height, height],
                color=LAG_EDGE, lw=max(0.8, stroke), zorder=2)
    ax.bar(x[:4], values[:4], bottom=np.r_[0, running[:-1]], width=width,
           color=LAG_FILL, edgecolor=LAG_EDGE, linewidth=max(0.8, stroke), zorder=3)
    ax.bar(x[-1], values[-1], width=width, color=accent, edgecolor="#713951",
           linewidth=max(0.9, stroke), zorder=3)
    total = rows.iloc[-1]
    interval = ax.errorbar(x[-1], total.coefficient,
                          yerr=[[total.coefficient - total.hac_ci_low],
                                [total.hac_ci_high - total.coefficient]],
                          fmt="none", ecolor=PUBLICATION_INK, elinewidth=max(1.1, stroke),
                          capsize=4, capthick=max(0.9, stroke), zorder=4, label="95% HAC CI")
    add_legend(fig, [
        Patch(facecolor=LAG_FILL, edgecolor=LAG_EDGE, linewidth=max(0.8, stroke),
              label="Lag coefficient"),
        Patch(facecolor=accent, edgecolor="#713951", linewidth=max(0.9, stroke),
              label="Arithmetic sum"),
        interval,
        benchmark,
    ], 0.884)

    ax.set(xlim=(-0.62, 4.95), ylim=(0, 1.11), xticks=[],
           ylabel="DL coefficient (log-change ratio)")
    ax.set_yticks([0, 0.25, 0.50, 0.75, 1.00], ["0", "0.25", "0.50", "0.75", "1.00"])
    ax.tick_params(axis="y", length=3, pad=4)
    ax.yaxis.label.set_size(8.5)

    trans = ax.get_xaxis_transform()
    for coord, label, row in zip(x, ["Lag 0", "Lag 1", "Lag 2", "Lag 3", "Cumulative"],
                                 rows.itertuples(index=False)):
        weight = "bold" if label == "Cumulative" else "normal"
        ax.text(coord, -0.100, label, transform=trans, ha="center", va="center",
                fontsize=8.5, weight=weight)
        ax.text(coord, -0.235, number(row.coefficient), transform=trans, ha="center",
                va="center", fontsize=8.5, weight=weight)
        ax.text(coord, -0.351, f"[{number(row.hac_ci_low)}, {number(row.hac_ci_high)}]",
                transform=trans, ha="center", va="center", fontsize=8)
    ax.text(-0.62, -0.235, "Estimate", transform=trans, ha="right", va="center", fontsize=8)
    ax.text(-0.62, -0.351, "95% HAC CI", transform=trans, ha="right", va="center", fontsize=8)
    return fig, {"y_limits": list(ax.get_ylim())}


def scott_curve(draws):
    """Evaluate an equally weighted univariate Gaussian KDE with Scott's bandwidth."""
    bandwidth = float(draws.std(ddof=1) * draws.size ** (-1 / 5))
    lo = draws.min() - KDE_TAIL_BANDWIDTHS * bandwidth
    hi = draws.max() + KDE_TAIL_BANDWIDTHS * bandwidth
    grid = np.linspace(lo, hi, KDE_GRID)
    distances = (grid[:, None] - draws[None, :]) / bandwidth
    kernel_sum = np.exp(-0.5 * distances**2).sum(axis=1)
    # The common density constant cancels when each curve is scaled by its peak.
    return grid, RIDGE_HEIGHT * kernel_sum / kernel_sum.max(), bandwidth


def ridge_panel(panel, rows, draws, profile, stroke):
    label, series = OUTCOME_STYLE[panel]
    accent = SERIES_COLORS[series]
    pale = tint(accent, 0.70)
    fig = plt.figure(figsize=figure_size(journal_profile=profile,
                                        height=PANEL_HEIGHT_MM[panel] / 25.4))
    add_header(fig, panel, label, "Horizontal scales differ", profile)
    ax = fig.add_axes((0.110, 0.095, 0.590, 0.758))
    ax.spines[["top", "left", "right"]].set_visible(False)

    grid_curves = [scott_curve(draws[:, h]) for h in HORIZONS]
    lo = min(min(curve[0][0] for curve in grid_curves), rows.estimate.min(), 0)
    hi = max(max(curve[0][-1] for curve in grid_curves), rows.estimate.max(), 0)
    padding = 0.018 * (hi - lo)
    xmin, xmax = lo - padding, hi + padding
    ticks = MaxNLocator(nbins=7, steps=[1, 2, 2.5, 5, 10]).tick_values(xmin, xmax)
    ticks = ticks[(ticks > xmin) & (ticks < xmax)]
    ax.set(xlim=(xmin, xmax), ylim=(-0.50, 12.70), xticks=ticks)
    ref = ax.axvline(0, color=ZERO_COLOR, lw=max(0.8, stroke), ls=DASH, zorder=2.5,
                     label="Zero reference")

    baseline_offset = 0.145
    row_centres = 12 - np.asarray(HORIZONS) - baseline_offset
    ax.set_yticks(row_centres, [str(h) for h in HORIZONS])
    ax.tick_params(axis="x", length=3, pad=4)
    ax.tick_params(axis="y", length=0, pad=7)
    ax.set_xlabel("Percentage points per ≈1% monthly change in import unit value", fontsize=8.5)

    estimate_x, ci_x = 0.796, 0.974
    fig.text(0.027, 0.874, "Horizon", fontsize=8, weight="bold", va="center")
    fig.text(0.027, 0.850, "(months)", fontsize=8, va="center")
    fig.text(estimate_x, 0.874, "Estimate", fontsize=8, weight="bold", ha="right", va="center")
    fig.text(ci_x, 0.874, "95% MBB CI", fontsize=8, weight="bold", ha="right", va="center")
    fig.text(0.110, 0.874, "Cumulative LP coefficient", fontsize=8, weight="bold", va="center")
    trans = mpl.transforms.blended_transform_factory(fig.transFigure, ax.transData)
    for (grid, height, _bandwidth), y, row in zip(grid_curves, row_centres,
                                                  rows.itertuples(index=False)):
        base = y + baseline_offset
        ax.hlines(base, xmin, xmax, color=RULE, lw=max(0.50, stroke), zorder=0.5)
        ax.fill_between(grid, base, base + height, facecolor=pale, linewidth=0, zorder=1)
        ax.plot(grid, base + height, color=accent, lw=max(0.95, stroke), zorder=2)
        interval = ax.errorbar(row.estimate, y,
                               xerr=[[row.estimate - row.bootstrap_ci_low],
                                     [row.bootstrap_ci_high - row.estimate]],
                               fmt="none", ecolor=PUBLICATION_INK, elinewidth=max(0.95, stroke),
                               capsize=2.35, capthick=max(0.8, stroke), zorder=4,
                               label="95% MBB percentile CI")
        point, = ax.plot(row.estimate, y, "o", mfc=PUBLICATION_INK, mec="white",
                         ms=3.7, mew=0.45, zorder=5, label="Point estimate")
        ax.text(estimate_x, y, number(row.estimate), transform=trans,
                ha="right", va="center", fontsize=8.5)
        ax.text(ci_x, y, f"[{number(row.bootstrap_ci_low)}, {number(row.bootstrap_ci_high)}]",
                transform=trans, ha="right", va="center", fontsize=8.5)
    add_legend(fig, [
        Patch(facecolor=pale, edgecolor=accent, linewidth=max(0.95, stroke),
              label="Bootstrap density"),
        point,
        interval,
        ref,
    ], 0.918)
    return fig, {
        "x_limits": list(ax.get_xlim()),
        "scott_bandwidth_by_horizon": [curve[2] for curve in grid_curves],
        "ridge_height_in_rows": RIDGE_HEIGHT,
        "tail_bandwidths_past_draw_extrema": KDE_TAIL_BANDWIDTHS,
        "kde_points_per_horizon": KDE_GRID,
    }


def check_layout(fig, panel):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = []
    sizes = []
    for label in fig.findobj(Text):
        if not label.get_visible() or not label.get_text():
            continue
        box = label.get_window_extent(renderer=renderer)
        if box.width == 0 or box.height == 0:
            continue
        if label.get_fontsize() < 8 or not (
                0 <= box.x0 < box.x1 <= fig.bbox.x1 and 0 <= box.y0 < box.y1 <= fig.bbox.y1):
            raise ValueError(f"Figure 6{panel}: invalid print bounds or type size for {label.get_text()}")
        for previous_label, previous_box in boxes:
            if box.overlaps(previous_box):
                raise ValueError(f"Figure 6{panel}: overlapping text "
                                 f"{previous_label!r} and {label.get_text()!r}")
        boxes.append((label.get_text(), box))
        sizes.append(label.get_fontsize())
    return {"text_count": len(boxes), "font_size_range_pt": [min(sizes), max(sizes)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", choices=["A", "B", "C", "all"], default="all")
    parser.add_argument("--profile", choices=JOURNAL_PROFILES, default="generic")
    parser.add_argument("--submission", action="store_true",
                        help="Add the selected journal profile's submission export.")
    parser.add_argument("--outdir", type=Path, default=HERE)
    args = parser.parse_args()

    rows, draws, receipt = load_figure_data()
    font = apply_style_v2(args.profile)
    mpl.rcParams.update({"axes.grid": False, "figure.constrained_layout.use": False,
                         "svg.hashsalt": "figure6-full-new"})
    stroke = JOURNAL_PROFILES[args.profile].min_stroke_pt
    print(f"Figure 6 font: {font}")
    panels = ["A", "B", "C"] if args.panel == "all" else [args.panel]
    receipt["plotting"] = {"profile": args.profile, "font_family": font,
                           "matplotlib": mpl.__version__, "numpy": np.__version__, "panels": {}}
    for panel in panels:
        if panel == "A":
            fig, geometry = waterfall(rows[panel], args.profile, stroke)
        else:
            fig, geometry = ridge_panel(panel, rows[panel], draws[panel], args.profile, stroke)
        name = f"Figure_6{panel}"
        geometry.update(check_layout(fig, panel))
        geometry["size_mm"] = [round(v * 25.4, 6) for v in fig.get_size_inches()]
        receipt["plotting"]["panels"][panel] = geometry
        outputs = save_fig(fig, name, args.outdir, tiff=True, preview_rgb=True,
                           journal_profile=args.profile, submission=args.submission)
        svg = args.outdir / f"{name}.svg"
        fig.savefig(svg, metadata={"Date": None})
        plt.close(fig)
        print(f"{name}: {', '.join([*(p.name for p in outputs.values()), svg.name])}")
    suffix = "" if args.panel == "all" else f"_{args.panel}"
    figure_source(rows).to_csv(args.outdir / f"figure6_source{suffix}.csv", index=False,
                               encoding="utf-8-sig")
    (args.outdir / f"figure6_provenance{suffix}.json").write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
