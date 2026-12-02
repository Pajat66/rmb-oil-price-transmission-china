"""Draw the three independent Figure 7 panels from verified stability evidence."""

import argparse
import json
from pathlib import Path
import sys

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.legend_handler import HandlerBase
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.text import Text
from matplotlib.ticker import FixedLocator, FuncFormatter
from matplotlib.transforms import blended_transform_factory
import numpy as np
import pandas as pd

from figure7_data import (
    FORMAL_HORIZONS, HORIZONS, KEY, OUTCOMES, ROOT, TESTS, THRESHOLD, load_figure_data,
)

sys.path.insert(0, str(ROOT))
from src.plotting.visualization.paper_style import (
    JOURNAL_PROFILES, PUBLICATION_INK, SERIES_COLORS, ZERO_COLOR, apply_style_v2,
    figure_size, save_fig, tint,
)


HERE = Path(__file__).resolve().parent
HEIGHT_MM = {"A": 134, "B": 111, "C": 93}
SIGNED_ANCHORS = [
    (0.0, "#093C77"), (0.16, "#005EB5"), (0.30, "#3186CF"), (0.43, "#A0C8E7"),
    (0.5, "#F2F1EC"),
    (0.57, "#F3BC94"), (0.70, "#E8612D"), (0.84, "#BE3C14"), (1.0, "#8A260B"),
]
DASH = (0, (3, 2.5))
RULE = "#CFD5D8"
UNIT = "Percentage points per ≈1% monthly change in RMB oil price"
MARKER_LINE = 1.15


def outcome_color(outcome):
    return SERIES_COLORS[OUTCOMES[outcome].lower()]


def make_figure(panel, heading, note, profile):
    fig = plt.figure(figsize=figure_size(journal_profile=profile, height=HEIGHT_MM[panel] / 25.4))
    fig.text(0.027, 0.951, heading, va="center", weight="bold", fontsize=10)
    fig.text(0.973, 0.951, note, ha="right", va="center", fontsize=8)
    return fig


def legend(fig, handles, y, handler_map=None):
    fig.legend(handles=handles, bbox_to_anchor=(0.064, y), loc="upper left",
               ncol=len(handles), frameon=False, fontsize=8, columnspacing=1.25,
               handlelength=2.15, handletextpad=0.60, borderaxespad=0,
               borderpad=0.16, handler_map=handler_map)


def row_positions(horizons):
    step = len(horizons) + 0.47
    return {(outcome, h): 2 * step + len(horizons) - 1 - i * step - j
            for i, outcome in enumerate(OUTCOMES) for j, h in enumerate(horizons)}


def row_labels(fig, ax, positions, horizons, stroke):
    """Use text and a small outcome-color rule to group rows consistently."""
    transform = blended_transform_factory(fig.transFigure, ax.transData)
    for i, outcome in enumerate(OUTCOMES):
        top, bottom = positions[outcome, horizons[0]], positions[outcome, horizons[-1]]
        middle = (top + bottom) / 2
        ax.plot([0.027, 0.027], [top + 0.26, bottom - 0.26], transform=transform,
                lw=max(1.8, stroke), color=outcome_color(outcome),
                solid_capstyle="butt", clip_on=False)
        ax.text(0.041, middle, OUTCOMES[outcome], transform=transform, weight="bold",
                va="center", fontsize=8.5)
        for h in horizons:
            ax.text(0.113, positions[outcome, h], str(h), transform=transform,
                    ha="right", va="center", fontsize=8.5)
        if i < len(OUTCOMES) - 1:
            following = list(OUTCOMES)[i + 1]
            divider = (bottom + positions[following, horizons[0]]) / 2
            ax.axhline(divider, color=RULE, lw=max(0.52, stroke), zorder=0.2)


def style_rows(ax, positions):
    ax.set_ylim(-0.57, max(positions.values()) + 0.57)
    ax.set_yticks([])
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="x", length=3, pad=4, labelsize=8)


class StripKey:
    """Legend proxy for an estimate strip and an optional positional mark."""

    def __init__(self, text, level, *, hatched=False):
        self.text = text
        self.level = level
        self.hatched = hatched

    def get_label(self):
        return self.text


class StripHandler(HandlerBase):
    def create_artists(self, legend, orig_handle, xdescent, ydescent, width, height,
                       fontsize, trans):
        x, y = -xdescent, -ydescent
        if orig_handle.hatched:
            return [Rectangle((x, y), width, height, facecolor="white", edgecolor=ZERO_COLOR,
                              hatch="////", linewidth=0.55, transform=trans)]
        tile = Rectangle((x, y + height * 0.20), width, height * 0.60,
                         facecolor="#D9D3C9", linewidth=0.55, edgecolor="#66635F",
                         transform=trans)
        if orig_handle.level is None:
            return [tile]
        center = y + orig_handle.level * height
        mark = Line2D([x, x + width], [center, center], color=PUBLICATION_INK,
                      lw=0.9, transform=trans, solid_capstyle="butt")
        return [tile, mark]


def rail(ax, selected, level, color, width, *, inset=0.0):
    # Consolidate adjacent months into contiguous strokes on the CI rails.
    # For the negative-estimate encoding, keep a short tick inside each month.
    if inset:
        start = end = np.flatnonzero(selected)
    else:
        edges = np.diff(np.r_[False, np.asarray(selected, dtype=bool), False].astype(int))
        start = np.flatnonzero(edges == 1)
        end = np.flatnonzero(edges == -1) - 1
    if len(start):
        ax.hlines(np.full(len(start), level), start - 0.5 + inset, end + 0.5 - inset, colors=color,
                  linewidth=width, zorder=4)


def render_figure7a(rolling, summary, profile, stroke):
    fig = make_figure("A", "Rolling-window coefficients", "120 months per window", profile)
    ax = fig.add_axes((0.143, 0.228, 0.706, 0.607))
    positions = row_positions(HORIZONS)
    start, end = pd.Period(rolling.end.min(), "M"), pd.Period(rolling.end.max(), "M")
    months = pd.period_range(start, end, freq="M")
    limit = float(np.ceil(100 * rolling.coefficient.abs().max()) / 100)
    norm = Normalize(vmin=-limit, vmax=limit)
    cmap = LinearSegmentedColormap.from_list("rolling_blue_orange", SIGNED_ANCHORS, N=256)

    row_labels(fig, ax, positions, HORIZONS, stroke)
    style_rows(ax, positions)
    percentages = summary.set_index(KEY).fraction_ci_includes_zero
    transform = blended_transform_factory(fig.transFigure, ax.transData)
    for key, group in rolling.groupby(KEY, sort=False):
        y = positions[key]
        label = f"{OUTCOMES[key[0]].lower()}-h{key[1]}"
        x = pd.PeriodIndex(group.end, freq="M").asi8 - start.ordinal
        vertices = [[(month - 0.5, y - 0.285), (month + 0.5, y - 0.285),
                     (month + 0.5, y + 0.285), (month - 0.5, y + 0.285)] for month in x]
        coefficient = group.coefficient.to_numpy()
        if np.any(np.abs(coefficient) > limit):
            raise ValueError("Rolling estimate exceeds the displayed color scale")
        cells = PolyCollection(vertices, array=coefficient, cmap=cmap, norm=norm,
                               edgecolors="none", antialiased=False, zorder=2,
                               gid=f"rolling-cells-{label}")
        ax.add_collection(cells)
        tail = len(months) - 1 - x[-1]
        if tail:
            ax.add_patch(Rectangle((x[-1] + 0.5, y - 0.285), tail, 0.57,
                                   facecolor="white", edgecolor=ZERO_COLOR, hatch="////",
                                   linewidth=max(0.55, stroke), zorder=2, gid=f"tail-{label}"))
        rail(ax, group.estimate_negative, y, "white", max(1.28, stroke), inset=0.14)
        rail(ax, group.estimate_negative, y, PUBLICATION_INK, max(0.64, stroke), inset=0.14)
        rail(ax, group.ci_direction.eq("above_zero"), y + 0.365, PUBLICATION_INK,
             max(1.0, stroke))
        rail(ax, group.ci_direction.eq("below_zero"), y - 0.365, PUBLICATION_INK,
             max(1.0, stroke))
        ax.text(0.967, y, f"{percentages.loc[key]:.1%}", transform=transform,
                ha="right", va="center", fontsize=8.5)
    ax.set_xlim(-0.5, len(months) - 0.5)
    dates = [start, *[pd.Period(f"{year}-01", "M") for year in (2012, 2016, 2020, 2024)], end]
    ax.set_xticks([month.ordinal - start.ordinal for month in dates],
                  [dates[0].strftime("%b %Y"), *[str(month.year) for month in dates[1:-1]],
                   dates[-1].strftime("%b %Y")])
    ax.get_xticklabels()[0].set_ha("left")
    ax.get_xticklabels()[-1].set_ha("right")
    ax.set_xlabel("Rolling-window end (origin month)", fontsize=8.5, labelpad=6)
    fig.text(0.113, 0.855, "h (mo.)", ha="right", va="center", fontsize=8, weight="bold")
    fig.text(0.967, 0.854, "95% HAC CI\nincludes 0", ha="right", va="center",
             multialignment="right", fontsize=8, weight="bold")
    legend(fig, [
        StripKey("Estimate < 0", 0.50),
        StripKey("CI above 0", 1.0),
        StripKey("CI below 0", 0.0),
        StripKey("CI includes 0", None),
        StripKey("Ineligible month", 0.50, hatched=True),
    ], 0.918, {StripKey: StripHandler()})
    cax = fig.add_axes((0.248, 0.091, 0.495, 0.023))
    colorbar = fig.colorbar(mpl.cm.ScalarMappable(cmap=cmap, norm=norm), cax=cax,
                            orientation="horizontal", ticks=[-limit, -limit / 2, 0, limit / 2, limit])
    colorbar.solids.set_rasterized(False)
    colorbar.solids.set_edgecolor("face")
    colorbar.solids.set_linewidth(0.42)
    colorbar.outline.set_linewidth(max(0.65, stroke))
    cax.tick_params(length=2.5, pad=3, labelsize=8)
    cax.set_xlabel("Period coefficient (pp per ≈1% monthly change in RMB oil price)",
                   fontsize=8.5, labelpad=4)
    return fig, dict(coefficient_limits=[-limit, limit], palette_anchors=SIGNED_ANCHORS,
                     first_origin=str(start), last_calendar_month=str(end), cells=len(rolling),
                     above_zero=int(summary.ci_above_zero.sum()), below_zero=int(summary.ci_below_zero.sum()),
                     includes_zero=int(summary.ci_includes_zero.sum()), rows=len(positions))


def reference(ax, location, stroke, label):
    return ax.axvline(location, color=ZERO_COLOR, ls=DASH, lw=max(0.85, stroke),
                      zorder=0.7, label=label)


def rounded_axis(ax, values, step):
    limit = float(np.ceil(np.max(np.abs(values)) / step) * step)
    ax.set_xlim(-limit * 1.04, limit * 1.04)
    ax.xaxis.set_major_locator(FixedLocator(np.linspace(-limit, limit, 5)))
    ax.xaxis.set_major_formatter(FuncFormatter(
        lambda x, _pos: ("0" if x == 0 else f"{x:.2f}").replace("-", "−")))
    return list(ax.get_xlim())


def render_figure7b(endpoints, profile, stroke):
    fig = make_figure("B", "Recursive estimates and endpoint contrasts",
                      f"Initial N = {endpoints.N_initial.iloc[0]}", profile)
    positions = row_positions(HORIZONS)
    left = fig.add_axes((0.143, 0.144, 0.326, 0.674))
    right = fig.add_axes((0.542, 0.144, 0.324, 0.674))
    for ax in (left, right):
        style_rows(ax, positions)
        zero = reference(ax, 0, stroke, "Zero")
    row_labels(fig, left, positions, HORIZONS, stroke)
    for left_outcome, right_outcome in zip(list(OUTCOMES)[:-1], list(OUTCOMES)[1:]):
        level = (positions[left_outcome, HORIZONS[-1]] + positions[right_outcome, HORIZONS[0]]) / 2
        right.axhline(level, color=RULE, lw=max(0.52, stroke), zorder=0.2)
    fig.text(0.113, 0.848, "h (mo.)", ha="right", va="center", fontsize=8, weight="bold")
    fig.text(0.143, 0.848, "Recursive estimates", va="center", fontsize=9, weight="bold")
    fig.text(0.542, 0.848, "Final − initial (paired 95% HAC12 CI)", va="center",
             fontsize=9, weight="bold")
    fig.text(0.972, 0.848, "Holm p", ha="right", va="center", fontsize=8, weight="bold")
    labels = blended_transform_factory(fig.transFigure, right.transData)
    for row in endpoints.itertuples(index=False):
        y = positions[row.outcome, row.horizon]
        color = outcome_color(row.outcome)
        label = f"{OUTCOMES[row.outcome].lower()}-h{row.horizon}"
        left.hlines(y, row.path_min, row.path_max, lw=max(1.65, stroke), color=color, zorder=2,
                    gid=f"recursive-range-{label}")
        left.vlines([row.path_min, row.path_max], y - 0.10, y + 0.10, color=color,
                    lw=max(1.15, stroke), zorder=2)
        left.plot(row.initial_coefficient, y + 0.19, marker="o", mfc="white", mec=color,
                  ms=4.65, mew=max(MARKER_LINE, stroke), zorder=3, gid=f"initial-{label}")
        left.plot(row.final_coefficient, y - 0.19, marker="D", mfc=color, mec=color,
                  ms=4.55, mew=0.45, zorder=4, gid=f"final-{label}")
        estimate, _caps, (interval,) = right.errorbar(
            row.estimate, y, xerr=[[row.estimate - row.ci_low], [row.ci_high - row.estimate]],
            fmt="s", color=color, mfc=color, mec=color, ms=3.6, mew=0.65,
            elinewidth=max(1.4, stroke), capsize=2.5, capthick=max(1.05, stroke), zorder=3)
        estimate.set_gid(f"contrast-estimate-{label}")
        interval.set_gid(f"contrast-ci-{label}")
        right.text(0.972, y, f"{row.holm_p:.4f}", transform=labels, ha="right", va="center",
                   fontsize=8.5, weight="bold" if row.holm_p < THRESHOLD else "normal")
    left_limits = rounded_axis(left, endpoints[["path_min", "path_max"]].to_numpy(), 0.02)
    right_limits = rounded_axis(right, endpoints[["ci_low", "ci_high"]].to_numpy(), 0.02)
    legend(fig, [
        Line2D([], [], color=PUBLICATION_INK, lw=1.65, label="Observed min–max"),
        Line2D([], [], marker="o", mfc="white", mec=PUBLICATION_INK, mew=MARKER_LINE,
               ls="none", ms=4.65, label="Initial"),
        Line2D([], [], marker="D", color=PUBLICATION_INK, ls="none", ms=4.55, label="Final"),
        Line2D([], [], marker="s", color=PUBLICATION_INK, lw=1.4, ms=3.6, label="Contrast + CI"),
        zero,
    ], 0.909)
    fig.text(0.499, 0.045, UNIT, ha="center", va="center", fontsize=8.5)
    return fig, dict(path_limits=left_limits, contrast_limits=right_limits, rows=len(endpoints),
                     holm_endpoints=int(endpoints.holm_p.lt(THRESHOLD).sum()))


def render_figure7c(formal, profile, stroke):
    rejected = int((formal.bh_reject_5pct | formal.holm_reject_5pct).sum())
    fig = make_figure("C", "Bootstrap-calibrated stability tests",
                      f"{rejected} of {len(formal)} rejected after adjustment", profile)
    positions = row_positions(FORMAL_HORIZONS)
    for col, (test, title) in enumerate(TESTS.items()):
        left = 0.143 + col * 0.280
        ax = fig.add_axes((left, 0.148, 0.247, 0.654))
        style_rows(ax, positions)
        if col == 0:
            row_labels(fig, ax, positions, FORMAL_HORIZONS, stroke)
        else:
            for first, following in zip(list(OUTCOMES)[:-1], list(OUTCOMES)[1:]):
                y = (positions[first, FORMAL_HORIZONS[-1]]
                     + positions[following, FORMAL_HORIZONS[0]]) / 2
                ax.axhline(y, color=RULE, lw=max(0.52, stroke), zorder=0.2)
        ax.set_xlim(0, 1)
        ax.set_xticks([0, 0.25, 0.50, 0.75, 1], ["0", "0.25", "0.50", "0.75", "1"])
        threshold = reference(ax, THRESHOLD, stroke, "0.05 threshold")
        fig.text(left, 0.832, title, va="center", fontsize=9.5, weight="bold")
        for row in formal.loc[formal.test.eq(test)].itertuples(index=False):
            y = positions[row.outcome, row.horizon]
            color = outcome_color(row.outcome)
            label = f"{test}-{OUTCOMES[row.outcome].lower()}-h{row.horizon}"
            ax.plot([row.bootstrap_p, row.fdr_q], [y + 0.14, y - 0.14],
                    color=tint(color, 0.40), lw=max(0.8, stroke), zorder=2)
            ax.plot(row.bootstrap_p, y + 0.14, marker="o", mfc="white", mec=color,
                    ms=4.55, mew=max(MARKER_LINE, stroke), clip_on=False, zorder=3,
                    gid=f"formal-p-{label}")
            ax.plot(row.fdr_q, y - 0.14, marker="D", mfc=color, mec=color,
                    ms=4.45, mew=0.45, clip_on=False, zorder=4, gid=f"formal-q-{label}")
    fig.text(0.113, 0.832, "h (mo.)", ha="right", va="center", fontsize=8, weight="bold")
    legend(fig, [
        Line2D([], [], marker="o", mfc="white", mec=PUBLICATION_INK, mew=MARKER_LINE,
               ls="none", ms=4.55, label="Raw bootstrap p"),
        Line2D([], [], marker="D", color=PUBLICATION_INK, ls="none", ms=4.45, label="BH-adjusted q"),
        threshold,
    ], 0.894)
    fig.text(0.550, 0.054, "Bootstrap p / BH-adjusted q", ha="center", va="center", fontsize=8.5)
    return fig, dict(probability_limits=[0, 1], threshold=THRESHOLD, tests=len(formal),
                     method_families={test: int(formal.test.eq(test).sum()) for test in TESTS})


def check_layout(fig, panel):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes, sizes = [], []
    for label in fig.findobj(Text):
        if not label.get_visible() or not label.get_text():
            continue
        box = label.get_window_extent(renderer)
        if box.width == 0 or box.height == 0:
            continue
        if label.get_fontsize() < 8 or not (
                0 <= box.x0 < box.x1 <= fig.bbox.x1 and 0 <= box.y0 < box.y1 <= fig.bbox.y1):
            raise ValueError(f"Figure 7{panel}: print-size overflow for {label.get_text()!r}")
        for previous, bounds in boxes:
            if box.overlaps(bounds):
                raise ValueError(f"Figure 7{panel}: {previous!r} overlaps {label.get_text()!r}")
        boxes.append((label.get_text(), box))
        sizes.append(label.get_fontsize())
    return dict(text_count=len(boxes), font_size_range_pt=[min(sizes), max(sizes)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", choices=["A", "B", "C", "all"], default="all")
    parser.add_argument("--profile", choices=JOURNAL_PROFILES, default="generic")
    parser.add_argument("--submission", action="store_true")
    parser.add_argument("--outdir", type=Path, default=HERE)
    args = parser.parse_args()
    rolling, summaries, recursive, endpoints, formal, receipt = load_figure_data()
    render = {
        "A": (render_figure7a, (rolling, summaries)),
        "B": (render_figure7b, (endpoints,)),
        "C": (render_figure7c, (formal,)),
    }
    sources = {
        "A": {"rolling_paths": rolling, "rolling_summary": summaries},
        "B": {"recursive_paths": recursive, "recursive_endpoints": endpoints},
        "C": {"formal_tests": formal},
    }
    font = apply_style_v2(args.profile)
    mpl.rcParams.update({"axes.grid": False, "figure.constrained_layout.use": False,
                         "svg.hashsalt": "figure7-2026-10", "hatch.linewidth": 0.65})
    stroke = JOURNAL_PROFILES[args.profile].min_stroke_pt
    receipt["plotting"] = dict(profile=args.profile, font_family=font, matplotlib=mpl.__version__,
                               numpy=np.__version__, pandas=pd.__version__, panels={})
    panels = render if args.panel == "all" else [args.panel]
    for panel in panels:
        draw, data = render[panel]
        fig, geometry = draw(*data, args.profile, stroke)
        geometry.update(check_layout(fig, panel))
        geometry["size_mm"] = [round(value * 25.4, 6) for value in fig.get_size_inches()]
        receipt["plotting"]["panels"][panel] = geometry
        name = f"Figure_7{panel}"
        save_fig(fig, name, args.outdir, tiff=True, preview_rgb=True,
                 journal_profile=args.profile, submission=args.submission)
        fig.savefig(args.outdir / f"{name}.svg", metadata={"Date": None})
        plt.close(fig)
        for suffix, frame in sources[panel].items():
            frame.to_csv(args.outdir / f"figure7_{suffix}.csv", index=False, encoding="utf-8-sig")
        print(f"{name}: four assets, {font}, {geometry['size_mm']} mm")
    suffix = "" if args.panel == "all" else f"_{args.panel}"
    (args.outdir / f"figure7_provenance{suffix}.json").write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
