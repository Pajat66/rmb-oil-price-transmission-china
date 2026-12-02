"""Export two independently laid-out Figure 4 panels from archived LP draws."""
from argparse import ArgumentParser
import csv
import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, MaxNLocator
import numpy as np

from figure4_data import DRAWS, HORIZONS, ROOT, read_distributions, require

sys.path.insert(0, str(ROOT))
from src.plotting.visualization.paper_style import (
    JOURNAL_PROFILES, PUBLICATION_INK, SERIES_COLORS, ZERO_COLOR,
    apply_style_v2, figure_size, save_fig, tint,
)

HERE = Path(__file__).resolve().parent
HEIGHT = 124
MARGIN, PLOT_LEFT, VALUE_WIDTH = 4.7, 43, 22
RIDGE_HEIGHT, ROW_PITCH, GROUP_GAP = 9.7, 8.8, 3.3
FIRST_BASE, TOP, BOTTOM = 33.0, 21.9, 113.3
DENSITY_COLOR = "#525252"
WHITE_MIX = .40
CONTRAST_COLORS = {
    "Fuel − PPI": "#6E3CBC",
    "Fuel − CPI": "#008A9B",
    "PPI − CPI": "#B12F67",
}
TITLE_SIZE, BODY_SIZE, NOTE_SIZE = 10, 8.5, 8
DENSITY_WIDTH, CI_WIDTH, CI_CAP = 1.05, 1.2, 4.5
ZERO_DASH = (0, (3, 2.6))


def gaussian_density(draws, bandwidth):
    """Univariate Gaussian KDE with the supplied Scott bandwidth."""
    grid = np.linspace(draws.min()-4*bandwidth, draws.max()+4*bandwidth, 481)
    z = (grid[:, None]-draws[None, :])/bandwidth
    density = np.exp(-.5*z*z).mean(axis=1)/(bandwidth*np.sqrt(2*np.pi))
    return grid, density


def common_limits(panels):
    rows = [row for distributions in panels.values() for row in distributions]
    low = min(0., min(row.draws.min()-4*row.bandwidth for row in rows))
    high = max(0., max(row.draws.max()+4*row.bandwidth for row in rows))
    pad = .02*(high-low)
    return float(low-pad), float(high+pad)


def draw(rows, profile, font, limits):
    panel = rows[0].panel
    size = figure_size(columns=2, height=HEIGHT/25.4, journal_profile=profile)
    width = size[0]*25.4
    fig = plt.figure(figsize=size, dpi=144, layout="none")
    right = width-MARGIN
    plot_right = right-VALUE_WIDTH
    labels = list(dict.fromkeys(row.label for row in rows))
    by_row = {(row.label,row.horizon): row for row in rows}
    curves = {key: gaussian_density(row.draws, row.bandwidth) for key,row in by_row.items()}
    stroke = JOURNAL_PROFILES[profile].min_stroke_pt

    def label(x, y, content, *, size=NOTE_SIZE, weight="normal", align="left"):
        return fig.text(x/width, 1-y/HEIGHT, content, fontsize=size, fontweight=weight,
                        ha=align, va="center", color=PUBLICATION_INK)

    def swatch(x, y, color, length=2.8):
        fig.add_artist(Line2D([x/width,(x+length)/width], [1-y/HEIGHT]*2, color=color,
                              lw=2.5, solid_capstyle="butt", transform=fig.transFigure))

    label(MARGIN, 4.4, "Cumulative LP associations" if panel == "A" else "Paired cumulative contrasts",
          size=TITLE_SIZE, weight="bold")
    label(right, 4.4, f"{DRAWS:,} draws · 12-month blocks", align="right")
    handles = [Patch(facecolor=tint(DENSITY_COLOR,.55), edgecolor=DENSITY_COLOR, linewidth=DENSITY_WIDTH),
               Line2D([], [], color=PUBLICATION_INK, marker="o", ms=3.8, ls="none"),
               Line2D([], [], color=PUBLICATION_INK, lw=CI_WIDTH),
               Line2D([], [], color=ZERO_COLOR, lw=max(.8,stroke), ls=ZERO_DASH)]
    entries = ["Bootstrap density" if panel == "A" else "Paired bootstrap density",
               "Point estimate", "95% percentile CI", "Zero" if panel == "A" else "Zero difference"]
    if panel == "B":
        handles.append(Line2D([], [], color=PUBLICATION_INK, marker="s", ms=3.5, ls="none"))
        entries.append("BH q < 0.05")
    legend = fig.legend(handles, entries, loc="center left", bbox_to_anchor=(MARGIN/width,1-11.8/HEIGHT),
                        borderaxespad=0, handlelength=2.05, handletextpad=.46, columnspacing=1.2,
                        frameon=False, ncol=len(entries), fontsize=NOTE_SIZE)

    ax = fig.add_axes((PLOT_LEFT/width, 1-BOTTOM/HEIGHT, (plot_right-PLOT_LEFT)/width, (BOTTOM-TOP)/HEIGHT))
    ax.set(xlim=limits, ylim=(BOTTOM,TOP), yticks=[])
    ax.spines[["top","left","right"]].set_visible(False)
    ax.grid(False)
    ax.minorticks_off()
    ax.tick_params(top=False, length=2.1, pad=1.8, labelsize=BODY_SIZE)
    locator = MaxNLocator(nbins=7, steps=[1, 2, 2.5, 5, 10])
    ax.set_xticks([tick for tick in locator.tick_values(*limits) if limits[0] < tick < limits[1]])
    ax.xaxis.set_major_formatter(FuncFormatter(
        lambda value, _: f"{value:.3f}".rstrip("0").rstrip(".").replace("-", "−")
    ))
    label(MARGIN, 18.4, "Horizon", weight="bold")
    label(24.8, 18.4, "Outcome" if panel == "A" else "Contrast", weight="bold")
    label(right, 18.4, "Estimate" if panel == "A" else "BH q", weight="bold", align="right")

    for j, h in enumerate(HORIZONS):
        group_start = FIRST_BASE+j*(len(labels)*ROW_PITCH+GROUP_GAP)
        group_center = group_start+ROW_PITCH-1.5
        label(MARGIN, group_center-1.8, f"h = {h}", size=BODY_SIZE, weight="bold")
        label(MARGIN, group_center+2.3, f"N = {by_row[labels[0],h].n}")
        for i, name in enumerate(labels):
            row, (x, density) = by_row[name,h], curves[name,h]
            base = group_start+i*ROW_PITCH
            slug = f"{i}-h{h}"
            y_label = base-1.35
            color = SERIES_COLORS[row.series] if panel == "A" else CONTRAST_COLORS[row.label]
            swatch(20.8,y_label,color)
            label(24.8,y_label,name,size=BODY_SIZE)
            y = base-RIDGE_HEIGHT*density/density.max()
            # Peak-height scaling is purely vertical; every ridge shares the same x scale.
            ax.hlines(base,*limits,color="#D6D6D6",lw=.43,zorder=0)
            ax.fill_between(x,y,base,color=tint(color,WHITE_MIX),linewidth=0,
                            zorder=1+(j*len(labels)+i)*.04,gid=f"density-fill-{slug}")
            ax.plot(x,y,color=color,lw=max(DENSITY_WIDTH,stroke),zorder=3,gid=f"density-outline-{slug}")
            point_y = base-1.0
            ax.plot([row.lower,row.upper],[point_y,point_y],color=PUBLICATION_INK,lw=CI_WIDTH,
                    marker="|",ms=CI_CAP,mew=CI_WIDTH,solid_capstyle="butt",gid=f"interval-{slug}",zorder=4)
            ax.plot([row.estimate],[point_y],color=PUBLICATION_INK,marker="o",ls="none",
                    ms=3.8,mew=.45,markeredgecolor="white",gid=f"estimate-{slug}",zorder=5)
            if panel == "B":
                text = label(right,y_label,f"{row.q:.5f}",size=BODY_SIZE,align="right")
                text.set_gid(f"q-{slug}")
                if row.q < .05:
                    mark = Line2D([(right-15.6)/width],[1-y_label/HEIGHT],ls="none",marker="s",
                                  ms=3.5,mew=0,color=PUBLICATION_INK,transform=fig.transFigure,
                                  gid=f"bh-{slug}")
                    fig.add_artist(mark)
            else:
                label(right,y_label,f"{row.estimate:.4f}",size=BODY_SIZE,align="right")
            require(limits[0] < min(0.,x[0],row.lower,row.estimate)
                    and max(0.,x[-1],row.upper,row.estimate) < limits[1]
                    and TOP < y.min() <= base < BOTTOM,
                    f"Axis hides the density or interval for {name}, h={h}")

    ax.axvline(0,color=ZERO_COLOR,lw=max(.8,stroke),ls=ZERO_DASH,zorder=2,gid="zero-reference")
    label((PLOT_LEFT+plot_right)/2,120.5,"Percentage points per ≈1% monthly change in RMB oil cost",
          size=BODY_SIZE,align="center")
    verify_text(fig, [ax], legend, font)
    return fig, curves


def verify_text(fig, axes, legend, font):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    visible = [*fig.texts, *legend.get_texts()]
    for ax in axes:
        visible.extend(ax.get_xticklabels())
        visible.extend(ax.texts)
    extents = []
    for text in visible:
        name = text.get_text()
        require(text.get_fontfamily() == [font] and text.get_fontsize() in (TITLE_SIZE,BODY_SIZE,NOTE_SIZE),
                f"Unexpected typography: {name}")
        box = text.get_window_extent(renderer)
        require(fig.bbox.contains(box.x0,box.y0) and fig.bbox.contains(box.x1,box.y1),
                f"Text outside canvas: {name}")
        for other_name, other_box in extents:
            overlap = min(box.x1,other_box.x1)-max(box.x0,other_box.x0)
            overlap_y = min(box.y1,other_box.y1)-max(box.y0,other_box.y0)
            require(overlap <= .1 or overlap_y <= .1, f"Text overlap: {name} / {other_name}")
        extents.append((name,box))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE)
    parser.add_argument("--audit-dir", type=Path)
    parser.add_argument("--profile", choices=JOURNAL_PROFILES, default="generic")
    parser.add_argument("--submission", action="store_true")
    parser.add_argument("--panel", choices=("A","B","AB"), default="AB")
    args = parser.parse_args()
    panels, sources = read_distributions()
    limits = common_limits(panels)
    compiled = []
    audit = {"source_sha256": sources, "panels": {}}
    for panel in args.panel:
        rows = panels[panel]
        with plt.rc_context():
            font = apply_style_v2(args.profile, base_size=BODY_SIZE)
            plt.rcParams.update({"svg.hashsalt": f"rmb-oil-figure4-{panel}",
                                 "figure.constrained_layout.use": False, "path.simplify": False})
            fig, curves = draw(rows, args.profile, font, limits)
            name = f"Figure_4{panel}"
            save_fig(fig, name, outdir=args.output, tiff=True, journal_profile=args.profile,
                     preview_rgb=True, submission=args.submission)
            fig.savefig(args.output / f"{name}.svg", metadata={"Date": None})
            plt.close(fig)
        audit["panels"][panel] = {"font": font, "x_limits": limits, "groups": len(rows)}
        for row in rows:
            record = {field: getattr(row, field) for field in (
                "panel","label","horizon","n","sample_hash","estimate","lower","upper",
                "bootstrap_se","bootstrap_p","raw_p","q","holm_p","bandwidth")}
            record.update(draw_count=len(row.draws), min_draw=float(row.draws.min()),
                          max_draw=float(row.draws.max()), bh_square=panel == "B" and row.q < .05,
                          test_source="cumulative HAC" if panel == "A" else "centered paired MBB")
            compiled.append(record)
        if args.audit_dir:
            args.audit_dir.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(args.audit_dir / f"curves_{panel}.npz",
                                **{f"cell{i}": row.draws for i,row in enumerate(rows)},
                                **{f"curve{i}": np.column_stack(curves[row.label,row.horizon])
                                   for i,row in enumerate(rows)})
    suffix = "" if args.panel == "AB" else args.panel
    with (args.output / f"figure4{suffix}_distribution_data.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(compiled[0]))
        writer.writeheader()
        writer.writerows(compiled)
    if args.audit_dir:
        (args.audit_dir / "source_receipt.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(f"Verified and rendered {len(compiled)} distributions, {DRAWS:,} archived draws per distribution.")


if __name__ == "__main__":
    main()

