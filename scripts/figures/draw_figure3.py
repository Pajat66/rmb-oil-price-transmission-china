"""Render one Figure 3 from the sealed October 2026 period LP results."""
from argparse import ArgumentParser
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator
from matplotlib.transforms import blended_transform_factory
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from src.plotting.visualization.paper_style import (
    JOURNAL_PROFILES, PUBLICATION_INK, SERIES_COLORS, SERIES_MARKERS, ZERO_COLOR,
    apply_style_v2, figure_size, save_fig, tint,
)

from figure_inputs import load

OUTCOMES = {
    "d_fuel_power_inflation": ("fuel", "Fuel"),
    "d_ppi_inflation": ("ppi", "PPI"),
    "d_cpi_inflation": ("cpi", "CPI"),
}
HORIZONS = np.arange(13)
FDR_LIMIT = Decimal("0.05")
NUMERIC_FIELDS = {
    "estimate_new": "estimate",
    "hac_ci_low_new": "ci_low",
    "hac_ci_high_new": "ci_high",
    "hac_se_new": "hac_se",
    "raw_p_new": "raw_p",
    "fdr_q_new": "fdr_q",
    "holm_p_new": "holm_p",
}
DATA_FIELDS = [
    "outcome", "model", "horizon", "response_type", "N_new", "sample_start_new",
    "sample_end_new", "response_end_new", "hac_maxlags", *NUMERIC_FIELDS,
    "bh_reject_5pct_new", "holm_reject_5pct_new", "sample_hash",
]

HEIGHT = 98
LEFT = 32
RIGHT_MARGIN = 4.7
TOP, BOTTOM = 16.7, 70
EVIDENCE_Y = (78.5, 82.7, 86.9)
TITLE_SIZE, BODY_SIZE, NOTE_SIZE = 10, 8.5, 8
HORIZON_OFFSET = .19
CI_WIDTH, CAP_SIZE = .9, 4
PATH_WIDTH, POINT_SIZE = 1.2, 3.8
ZERO_STYLE = (0, (3, 2.6))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_results():
    return load("primary_lp")


def draw(results, profile, font):
    size = figure_size(columns=2, height=HEIGHT/25.4, journal_profile=profile)
    fig = plt.figure(figsize=size, dpi=144, layout="none")
    width = size[0] * 25.4
    right = width - RIGHT_MARGIN

    def label(x, y, value, *, size=NOTE_SIZE, weight="normal", align="left"):
        return fig.text(x/width, 1-y/HEIGHT, value, fontsize=size, fontweight=weight,
                        color=PUBLICATION_INK, ha=align, va="center")

    ax = fig.add_axes((LEFT/width, 1-BOTTOM/HEIGHT, (right-LEFT)/width, (BOTTOM-TOP)/HEIGHT))
    ax.set_xlim(-.58, 12.58)
    bottom_ci = min(0., min(float(row["hac_ci_low_new"]) for rows in results.values() for row in rows))
    top_ci = max(0., max(float(row["hac_ci_high_new"]) for rows in results.values() for row in rows))
    padding = (top_ci-bottom_ci) * .065
    low, high = bottom_ci-padding, top_ci+padding
    ax.set_ylim(low, high)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(False)
    ax.minorticks_off()
    ax.tick_params(top=False, right=False, length=2.3, pad=2.4, labelsize=BODY_SIZE)
    ax.set_xticks(HORIZONS)
    locator = MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10])
    ax.set_yticks([value for value in locator.tick_values(low, high) if low <= value <= high])
    ax.set_ylabel("Period coefficient (percentage points)", fontsize=BODY_SIZE, labelpad=5)
    zero = ax.axhline(0, color=ZERO_COLOR, lw=max(.8, JOURNAL_PROFILES[profile].min_stroke_pt),
                      linestyle=ZERO_STYLE, zorder=1, gid="zero-reference")

    handles, labels = [], []
    evidence = blended_transform_factory(ax.transData, fig.transFigure)
    for (outcome, (series, label_name)), offset, y in zip(
        OUTCOMES.items(), (-HORIZON_OFFSET, 0, HORIZON_OFFSET), EVIDENCE_Y, strict=True
    ):
        rows = results[outcome]
        x = HORIZONS + offset
        values = np.array([float(row["estimate_new"]) for row in rows])
        lower = np.array([float(row["hac_ci_low_new"]) for row in rows])
        upper = np.array([float(row["hac_ci_high_new"]) for row in rows])
        color = SERIES_COLORS[series]
        ci = ax.errorbar(x, values, yerr=[values-lower, upper-values], fmt="none",
                         ecolor=tint(color, .28), elinewidth=max(CI_WIDTH, JOURNAL_PROFILES[profile].min_stroke_pt),
                         capsize=CAP_SIZE/2, capthick=max(CI_WIDTH, JOURNAL_PROFILES[profile].min_stroke_pt),
                         zorder=2)
        for index, cap in enumerate(ci[1]):
            cap.set_gid(f"ci-cap-{series}-{index}")
        ci[2][0].set_gid(f"ci-stems-{series}")
        intervals = np.asarray(ci[2][0].get_segments())
        np.testing.assert_allclose(intervals[:, :, 1], np.column_stack((lower, upper)), rtol=0, atol=1e-16)

        line, = ax.plot(x, values, color=color, lw=PATH_WIDTH, ls="-", marker=SERIES_MARKERS[series],
                        markersize=POINT_SIZE, markeredgewidth=.4, markeredgecolor="white",
                        gid=f"estimates-{series}", zorder=3)
        handles.append(line)
        labels.append(label_name)
        marked = HORIZONS[[Decimal(row["fdr_q_new"]) < FDR_LIMIT for row in rows]]
        ax.plot(marked, np.full(len(marked), 1-y/HEIGHT), transform=evidence,
                marker="s", ls="none", ms=3.5, mew=0, color=PUBLICATION_INK,
                clip_on=False, zorder=4, gid=f"bh-{series}")
        label(LEFT-4, y, label_name, align="right")

    # A neutral sample interval key applies to all three series.
    interval_key = ax.errorbar([np.nan], [0], yerr=[1], fmt="none", capsize=CAP_SIZE/2,
                               ecolor=ZERO_COLOR, elinewidth=CI_WIDTH, capthick=CI_WIDTH)
    legend = fig.legend([*handles, interval_key, zero],
                        [*labels, "95% pointwise HAC CI", "Zero reference"],
                        loc="center left", bbox_to_anchor=(LEFT/width, 1-11/HEIGHT),
                        ncol=5, frameon=False, fontsize=NOTE_SIZE, borderaxespad=0,
                        handlelength=2.3, handletextpad=.55, columnspacing=1.6)
    label(4.7, 4.4, "Period local-projection coefficients", size=TITLE_SIZE, weight="bold")
    sample_sizes = [int(row["N_new"]) for row in next(iter(results.values()))]
    label(right, 4.4, f"N = {max(sample_sizes)}–{min(sample_sizes)} per outcome", align="right")
    label(4.7, EVIDENCE_Y[1], "BH q < 0.05")
    label((LEFT+right)/2, 93.1, "Horizon (months)", size=BODY_SIZE, align="center")
    check_text(fig, ax, legend, font)
    return fig


def check_text(fig, ax, legend, font):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    normal = [*fig.texts, *ax.get_xticklabels(), *ax.get_yticklabels(), ax.yaxis.label, *legend.get_texts()]
    extents = []
    for text in normal:
        require(text.get_fontfamily() == [font], f"Unexpected font: {text.get_text()}")
        box = text.get_window_extent(renderer)
        require(fig.bbox.contains(box.x0, box.y0) and fig.bbox.contains(box.x1, box.y1),
                f"Text outside the canvas: {text.get_text()}")
        for old_label, old_box in extents:
            if box.overlaps(old_box):
                raise ValueError(f"Overlapping labels: {old_label} and {text.get_text()}")
        extents.append((text.get_text(), box))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE)
    parser.add_argument("--profile", choices=JOURNAL_PROFILES, default="generic")
    parser.add_argument("--submission", action="store_true")
    args = parser.parse_args()
    results, digest = read_results()
    with plt.rc_context():
        font = apply_style_v2(args.profile, base_size=BODY_SIZE)
        plt.rcParams.update({"svg.hashsalt": "rmb-oil-figure3-final", "figure.constrained_layout.use": False})
        fig = draw(results, args.profile, font)
        save_fig(fig, "Figure_3", outdir=args.output, tiff=True, journal_profile=args.profile,
                 preview_rgb=True, submission=args.submission)
        fig.savefig(args.output / "Figure_3.svg", metadata={"Date": None})
        plt.close(fig)
    with (args.output / "figure3_period_data.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=DATA_FIELDS)
        writer.writeheader()
        writer.writerows(row for rows in results.values() for row in rows)
    print(f"Used 39 sealed period records. SHA-256 {digest}")


if __name__ == "__main__":
    main()

