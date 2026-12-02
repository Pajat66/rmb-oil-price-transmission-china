"""Render the final Figure 2 layouts from the sealed October 2026 inputs."""
from argparse import ArgumentParser
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.colors import to_rgba
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA_BINDING = HERE / "figure2_data.py"
sys.path[:0] = [str(ROOT), str(DATA_BINDING.parent)]

from figure2_data import read_coverage, require
from src.plotting.visualization.paper_style import (
    AVAILABILITY, JOURNAL_PROFILES, LOSS_HATCH, PUBLICATION_INK, SERIES_COLORS,
    ZERO_COLOR, apply_style_v2, figure_size, save_fig, style_boxplot, tint,
)

# Layout coordinates are millimetres from the top-left of the final canvas.
HEIGHT = {"A": 107, "B": 69}
MARGIN = 4.7
LABEL_X = 12
ROW_PITCH = 2.85
BAR_HEIGHT = 2.3
TITLE_SIZE = 10
HEADER_SIZE = 9
BODY_SIZE = 8.5
NOTE_SIZE = 8
PANEL_SIZE = 8
NOTE_INK = "#464646"
WHITE_MIX = 0.64
OBSERVATION_ROLES = ("macro_levels", "customs_levels", "transformed")
LOSS_STYLES = {
    "difference": ("First-difference loss", "loss_firstdiff", "loss_firstdiff"),
    "lag": ("Required lags", "loss_lag", "loss_lag"),
    "lead": ("Horizon truncation", "loss_truncation", "loss_truncation"),
    "missing": ("Missing", "missing_edge", "missing"),
}
STATES = {
    "available": ("Observed", None, None, "none"),
    "outside": ("Outside coverage", AVAILABILITY["outside"], None, "#C9CFD2"),
    "eligible": ("Eligible LP origin", AVAILABILITY["eligible_origin"], None, "none"),
    **{state: (label, tint(AVAILABILITY[role], .80), LOSS_HATCH[hatch], AVAILABILITY[role])
       for state, (label, role, hatch) in LOSS_STYLES.items()},
}


def canvas_mm(fig):
    return fig.get_size_inches() * 25.4


def axes_mm(fig, x, y, width, height):
    canvas_w, canvas_h = canvas_mm(fig)
    return fig.add_axes((x / canvas_w, 1 - (y + height) / canvas_h,
                         width / canvas_w, height / canvas_h))


def text(fig, x, y, content, *, size=BODY_SIZE, weight="normal", align="left"):
    canvas_w, canvas_h = canvas_mm(fig)
    return fig.text(x / canvas_w, 1 - y / canvas_h, content, fontsize=size,
                    color=NOTE_INK if size == NOTE_SIZE and weight == "normal" else PUBLICATION_INK,
                    fontweight=weight, ha=align, va="center")


def text_width(fig, label, size):
    font = FontProperties(family=plt.rcParams["font.family"], size=size)
    width_px, _, _ = fig.canvas.get_renderer().get_text_width_height_descent(label, font, False)
    return width_px * 25.4 / fig.dpi


def prepare_axis(ax):
    ax.spines[["top", "left", "right"]].set_visible(False)
    ax.tick_params(axis="x", which="major", top=False, bottom=True, length=2.3, pad=1.9)
    ax.minorticks_off()
    ax.grid(False)
    ax.set_yticks([])


def state_patch(target, state, x, y, width, height, *, observed_role=None,
                figure_units=False, name=None):
    _, face, hatch, edge = STATES[state]
    if state == "available":
        face = AVAILABILITY[observed_role]
    args = {}
    if figure_units:
        canvas_w, canvas_h = canvas_mm(target)
        x, y, width, height = (x / canvas_w, 1 - (y + height) / canvas_h,
                               width / canvas_w, height / canvas_h)
        args["transform"] = target.transFigure
    mark = Rectangle((x, y), width, height, facecolor=face, edgecolor=edge,
                     hatch=hatch, linewidth=.5, **args)
    mark.set_gid(name)
    if figure_units:
        target.add_artist(mark)
    else:
        target.add_patch(mark)
    return mark


def track(ax, row, y, number, observed_role):
    begin = 0
    for state, run in groupby(row.states):
        n = sum(1 for _ in run)
        patch = state_patch(ax, state, begin, y - BAR_HEIGHT / 2, n, BAR_HEIGHT,
                            observed_role=observed_role, name=f"track-{number}-{state}-{begin}")
        require(patch.get_x() == begin and patch.get_width() == n, "Coverage endpoints changed")
        begin += n
    require(begin == len(row.states), "Incomplete calendar coverage")


def availability_legend(fig, y, include_missing):
    colors = [
        ("available", "Macroeconomic data", "macro_levels"),
        ("available", "Customs data", "customs_levels"),
        ("available", "Transformed data", "transformed"),
        ("eligible", "Eligible LP origins", None),
    ]
    states = ("outside", "difference", "lag", "lead")
    conditions = [(state, STATES[state][0], None) for state in states]
    if include_missing:
        conditions.append(("missing", STATES["missing"][0], None))
    x = LABEL_X
    for i, condition in enumerate(conditions):
        entries = [(y + 4.15, condition)]
        if i < len(colors):
            entries.insert(0, (y, colors[i]))
        for row_y, (state, label, role) in entries:
            state_patch(fig, state, x, row_y - BAR_HEIGHT / 2, 4.8, BAR_HEIGHT,
                        observed_role=role, figure_units=True, name=f"key-{role or state}")
            text(fig, x + 6.2, row_y, label, size=NOTE_SIZE)
        x += 6.2 + max(text_width(fig, entry[1], NOTE_SIZE) for _, entry in entries) + 6.0


def sample_details(fig, y, months, groups, dates):
    starts = [tuple(row.states[:4]) for row in groups[2][1]]
    origins = [tuple(row.states[:4]) for row in groups[3][1]]
    require(len(set(starts)) == len(set(origins)) == 1, "Start patterns differ within a group")
    year = months[0].year
    date_range = f"{months[0]:%b}–{months[3]:%b} {year}"
    text(fig, LABEL_X, y, f"Start detail · {date_range}", size=HEADER_SIZE, weight="bold")
    detail_rows = ((starts[0], "Transformed"), (origins[0], "LP origins"))
    for i, (pattern, label) in enumerate(detail_rows):
        row_y = y + 7.2 + 3.5 * i
        text(fig, LABEL_X, row_y, label)
        for j, state in enumerate(pattern):
            x = 48 + 11 * j
            if i == 0:
                text(fig, x, y + 3.7, months[j].strftime("%b"), size=NOTE_SIZE, align="center")
            state_patch(fig, state, x - 4, row_y - BAR_HEIGHT / 2, 8, BAR_HEIGHT,
                        observed_role="transformed", figure_units=True,
                        name=f"detail-{i}-{j}-{state}")
    x = 109
    text(fig, x, y, "Last eligible origin", size=HEADER_SIZE, weight="bold")
    for i, (h, entry) in enumerate(dates.items()):
        row_y = y + 7.2 + 3.5 * i
        year, month = (int(part) for part in entry["last"].split("-"))
        end = months[(months.year == year) & (months.month == month)][0]
        text(fig, x, row_y, f"h = {h}")
        text(fig, x + 38, row_y, end.strftime("%b %Y"), align="right")


def draw_availability(fig, evidence):
    months, customs, groups, _, dates, _, _ = evidence
    rows = [row for _, tracks in groups for row in tracks]
    labels = [row.label for row in rows]
    left = LABEL_X + max(text_width(fig, label, BODY_SIZE) for label in labels) + 3.5
    counts_x = canvas_mm(fig)[0] - MARGIN
    right = counts_x - max(text_width(fig, str(row.n), BODY_SIZE) for row in rows) - 2.2
    grid_offset = 4.25
    top, bottom = 7.9 + grid_offset, 69.4 + grid_offset
    ax = axes_mm(fig, left, top, right - left, bottom - top)
    ax.set(xlim=(0, len(months)), ylim=(bottom, top))
    prepare_axis(ax)

    customs_start = months.get_loc(customs[0])
    ax.axvline(customs_start, zorder=0, linewidth=.65, color="#92999C",
               linestyle=(0, (2, 2)), gid="customs-start")
    year_ticks = [i for i, month in enumerate(months) if 40 < i < len(months) - 40
                  and month.month == 1 and month.year % 5 == 0]
    positions = sorted({*year_ticks, customs_start})
    ax.set_xticks([0, *positions, len(months)],
                  [months[0].strftime("%b %Y"), *[str(months[i].year) for i in positions],
                   months[-1].strftime("%b %Y")])
    ax.get_xticklabels()[0].set_horizontalalignment("left")
    ax.get_xticklabels()[-1].set_horizontalalignment("right")

    text(fig, MARGIN, 4.4, "Sample availability and LP eligibility", size=TITLE_SIZE, weight="bold")
    heading_y = 5.45 + grid_offset
    text(fig, counts_x, heading_y, "Data months", size=HEADER_SIZE, align="right", weight="bold")
    headings = ("Macroeconomic indicators", "Customs indicators",
                "Transformed variables", "Eligible LP origins")
    number = 0
    for (_, members), heading, role in zip(groups, headings, (*OBSERVATION_ROLES, None), strict=True):
        text(fig, LABEL_X, heading_y, heading, size=HEADER_SIZE, weight="bold")
        if role is None:
            text(fig, counts_x, heading_y, "LP origins", size=HEADER_SIZE, align="right", weight="bold")
        row_y = heading_y + 3.9
        for row in members:
            text(fig, LABEL_X, row_y, row.label)
            text(fig, counts_x, row_y, str(row.n), align="right")
            track(ax, row, row_y, number, role)
            number += 1
            row_y += ROW_PITCH
        heading_y = row_y + 1.7
    require(number == 15 and row_y - ROW_PITCH + BAR_HEIGHT / 2 < bottom,
            "Figure 2A requires room for all verified tracks")
    availability_legend(fig, 81.6, any(np.any(row.states == "missing") for row in rows))
    sample_details(fig, 92.0, months, groups, dates)


def stack_fliers(xs, lo, hi, width):
    """Separate nearby markers vertically while preserving all x coordinates."""
    order = (0, 1, -1, 2, -2, 3, -3, 4, -4)
    previous = dict.fromkeys(order, -np.inf)
    padding = 1.42  # millimetres relative to a 3.2 pt filled marker
    offsets = []
    for x in (xs - lo) * width / (hi - lo):
        lane = next((lane for lane in order if x - previous[lane] >= padding), None)
        require(lane is not None, "Outlier packing exceeded the available vertical space")
        previous[lane] = x
        offsets.append(padding * lane)
    return np.array(offsets)


def draw_distribution(fig, center, entry, profile, x, width):
    title, _, identity, n, stats = entry
    c = SERIES_COLORS[identity]
    y_half = 5.3
    ax = axes_mm(fig, x, center - y_half, width, 2 * y_half)
    xs = np.sort(stats["fliers"])
    span = np.r_[xs, stats["whislo"], stats["whishi"], 0]
    low, high = span.min() - .057 * np.ptp(span), span.max() + .057 * np.ptp(span)
    offsets = stack_fliers(xs, low, high, width)
    require(np.max(np.abs(offsets), initial=0) + .74 < y_half, f"Clipped fliers for {title}")
    ax.set(xlim=(low, high), ylim=(-y_half, y_half))
    prepare_axis(ax)
    locator = MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10], min_n_ticks=4)
    ax.set_xticks([v for v in locator.tick_values(low, high) if low < v < high])
    ax.axvline(0, color=ZERO_COLOR, linestyle=(0, (3, 2.6)),
               lw=max(.8, JOURNAL_PROFILES[profile].min_stroke_pt), zorder=1)
    plotted = ax.bxp([dict(stats, fliers=xs)], vert=False, positions=[0], widths=[4],
                     showfliers=True, patch_artist=True, manage_ticks=False)
    style_boxplot(plotted, c, WHITE_MIX, journal_profile=profile)
    points = plotted["fliers"][0]
    points.set_ydata(offsets)
    points.set_gid(f"outliers-{identity}")
    plotted["boxes"][0].set_gid(f"box-{identity}")
    for key in ("whiskers", "caps", "medians"):
        for i, mark in enumerate(plotted[key]):
            mark.set_gid(f"{key}-{identity}-{i}")
    vertices = plotted["boxes"][0].get_path().vertices[:, 0]
    require(min(vertices) == stats["q1"] and max(vertices) == stats["q3"], "Quartiles changed")
    require(np.array_equal(points.get_xdata(), xs) and
            np.all(plotted["medians"][0].get_xdata() == stats["med"]), "Median or outliers changed")
    for line, value in zip(plotted["caps"], (stats["whislo"], stats["whishi"])):
        require(np.all(line.get_xdata() == value), "Whisker endpoints changed")
    require(plotted["boxes"][0].get_edgecolor() == to_rgba(c) and
            plotted["boxes"][0].get_facecolor() == to_rgba(tint(c, WHITE_MIX)) and
            points.get_markerfacecolor() == points.get_markeredgecolor() == c,
            f"Palette mismatch for {title}")
    require(n > 0, "Empty distribution")


def draw_empirical(fig, evidence, profile):
    boxes = evidence[3]
    oil, *inflation = boxes
    inflation_unit = inflation[0][1]
    require(all(entry[1] == inflation_unit for entry in inflation),
            "The shared inflation label requires matching units")
    unit_heading = f"Inflation ({inflation_unit.lower()})"
    label_width = max(text_width(fig, entry[0], BODY_SIZE) for entry in boxes)
    left = LABEL_X + max(label_width, text_width(fig, unit_heading, NOTE_SIZE)) + 3.5
    right = canvas_mm(fig)[0] - MARGIN
    centers = (13.2, 28.0, 42.6, 57.2)

    text(fig, MARGIN, 4.4, "Empirical distributions", size=TITLE_SIZE, weight="bold")
    text(fig, right, 4.4, "Independent horizontal scales", size=NOTE_SIZE, align="right")
    text(fig, LABEL_X, centers[0] - 1.55, oil[0])
    text(fig, LABEL_X, centers[0] + 2.1, oil[1], size=NOTE_SIZE)
    text(fig, LABEL_X, centers[1] - 4.4, unit_heading, size=NOTE_SIZE)
    for center, entry in zip(centers[1:], inflation, strict=True):
        text(fig, LABEL_X, center, entry[0])
    for center, entry in zip(centers, boxes, strict=True):
        draw_distribution(fig, center, entry, profile, left, right - left)


def verify_text(fig, font):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    labels = fig.texts + [item for ax in fig.axes for item in ax.get_xticklabels()]
    laid_out = []
    for item in labels:
        if not item.get_visible() or not item.get_text():
            continue
        box = item.get_window_extent(renderer)
        name = item.get_text()
        require(item.get_fontsize() in {TITLE_SIZE, HEADER_SIZE, BODY_SIZE, NOTE_SIZE, PANEL_SIZE} and
                item.get_fontfamily() == [font] and
                item.get_color() in {PUBLICATION_INK, NOTE_INK}, f"Typography mismatch: {name}")
        require(fig.bbox.contains(box.x0, box.y0) and fig.bbox.contains(box.x1, box.y1),
                f"Text outside canvas: {name}")
        for previous, pbox in laid_out:
            w = min(box.x1, pbox.x1) - max(box.x0, pbox.x0)
            h = min(box.y1, pbox.y1) - max(box.y0, pbox.y0)
            require(w <= .1 or h <= .1, f"Text collision: {name} / {previous}")
        laid_out.append((name, box))


def render(args, evidence):
    for panel in args.panel:
        with plt.rc_context():
            font = apply_style_v2(args.profile, base_size=BODY_SIZE)
            plt.rcParams.update({"figure.constrained_layout.use": False, "hatch.linewidth": .6,
                                 "xtick.labelsize": BODY_SIZE,
                                 "svg.hashsalt": f"rmb-oil-figure2-final-{panel}"})
            size = figure_size(columns=2, height=HEIGHT[panel] / 25.4, journal_profile=args.profile)
            fig = plt.figure(figsize=size, dpi=144, layout="none")
            if panel == "A":
                draw_availability(fig, evidence)
            else:
                draw_empirical(fig, evidence, args.profile)
            verify_text(fig, font)
            name = f"Figure_2{panel}"
            save_fig(fig, name, outdir=args.output, tiff=not args.preview,
                     journal_profile=args.profile, preview_rgb=True, submission=args.submission)
            fig.savefig(args.output / f"{name}.svg", metadata={"Date": None})
            plt.close(fig)
    return font


def receipt(args, evidence, font):
    months, customs, groups, boxes, dates, hashes, count = evidence
    width_mm = figure_size(columns=2, journal_profile=args.profile)[0] * 25.4
    source = {"dimensions_mm": {panel: [width_mm, HEIGHT[panel]] for panel in args.panel},
              "font": font, "white_mix": WHITE_MIX,
              "profile": args.profile, "source_sha256": hashes, "lp_equations_checked": count,
              "calendar": [[idx[0].strftime("%Y-%m"), idx[-1].strftime("%Y-%m"), len(idx)]
                           for idx in (months, customs)], "lp": dates,
              "tracks": [{"label": t.label, "N": t.n, "calendar_counts":
                          {key: int((t.states == key).sum()) for key in STATES}}
                         for _, tracks in groups for t in tracks],
              "boxplots": [dict(name=name, unit=unit, N=n, series=identity,
                                outlier_n=len(s["fliers"]), fliers=np.sort(s["fliers"]).tolist(),
                                **{field: float(s[field]) for field in ("q1", "med", "q3", "whislo", "whishi")})
                           for name, unit, identity, n, s in boxes]}
    for file in (__file__, DATA_BINDING, ROOT / "src/plotting/visualization/paper_style.py"):
        path = Path(file).resolve()
        source["source_sha256"][path.relative_to(ROOT).as_posix()] = sha256(path.read_bytes()).hexdigest()
    args.audit_dir.mkdir(parents=True, exist_ok=True)
    (args.audit_dir / "source_receipt.json").write_text(json.dumps(source, indent=2), encoding="utf-8")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE)
    parser.add_argument("--audit-dir", type=Path)
    parser.add_argument("--profile", choices=JOURNAL_PROFILES, default="generic")
    parser.add_argument("--submission", action="store_true")
    parser.add_argument("--panel", choices=("A", "B", "AB"), default="AB")
    parser.add_argument("--preview", action="store_true", help="Skip the 600 dpi backup.")
    args = parser.parse_args()
    evidence = read_coverage(ROOT)
    font = render(args, evidence)
    if args.audit_dir:
        receipt(args, evidence, font)


if __name__ == "__main__":
    main()
