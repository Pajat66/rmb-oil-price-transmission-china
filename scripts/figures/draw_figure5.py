"""Draw the three aligned component or contrast paths from validated sealed inputs."""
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

from figure5_data import HORIZONS, OUTCOMES, ROOT, read_results, require

sys.path.insert(0, str(ROOT))
from src.plotting.visualization.paper_style import (
    JOURNAL_PROFILES, PUBLICATION_INK, SERIES_COLORS, ZERO_COLOR,
    apply_style_v2, figure_size, save_fig, tint,
)

HERE = Path(__file__).resolve().parent
HEIGHT, MARGIN, LEFT = 131, 4.7, 30
TOPS, AX_HEIGHT = (17.5,53.,88.5), 29.5
TITLE_SIZE, BODY_SIZE, NOTE_SIZE = 10, 8.5, 8
ZERO_STYLE = (0,(3,2.6))
FX_STYLE = (0,(3.2,2.15))
FX_EDGE = "#225F7C"
DIFFERENCE = "#98652C"
PREFIXES = ("brent","fx","difference")
FIELDS = {
    "brent": ("brent_coefficient","brent_ci_low","brent_ci_high"),
    "fx": ("fx_coefficient","fx_ci_low","fx_ci_high"),
    "difference": ("difference","hac_ci_low","hac_ci_high"),
}


def arrays(rows, series):
    return np.array([[float(r[key]) for r in rows] for key in FIELDS[series]])


def limits_for(outcome_rows):
    endpoints = np.concatenate([arrays(outcome_rows,series)[1:].ravel() for series in PREFIXES])
    # Two across-panel scales for an outcome would obscure the precision comparison.
    room = 1.07*float(np.max(np.abs(endpoints)))
    return -room, room


def line_style(series):
    if series == "brent":
        return dict(color=SERIES_COLORS["oil"], lw=1.4, ls="-", marker="o", ms=3.8,
                    mfc=SERIES_COLORS["oil"], mec="#684B00", mew=.55)
    if series == "fx":
        return dict(color=SERIES_COLORS["fx"], lw=1.5, ls=FX_STYLE, marker="D", ms=3.8,
                    mfc="white", mec=FX_EDGE, mew=.8)
    return dict(color=DIFFERENCE, lw=1.4, ls="-", marker="o", ms=3.8,
                mfc=DIFFERENCE, mec="white", mew=.4)


def draw(panel, results, profile, font):
    allowed = ("brent","fx") if panel == "A" else ("difference",)
    width_in, height_in = figure_size(columns=2,height=HEIGHT/25.4,journal_profile=profile)
    fig = plt.figure(figsize=(width_in,height_in),dpi=144,layout="none")
    width = width_in*25.4
    right = width-MARGIN
    min_stroke = JOURNAL_PROFILES[profile].min_stroke_pt

    def label(x,y,s,*,size=NOTE_SIZE,weight="normal",ha="left"):
        return fig.text(x/width,1-y/HEIGHT,s,fontsize=size,fontweight=weight,
                        ha=ha,va="center",color=PUBLICATION_INK)

    title = "Brent and FX coefficient paths" if panel == "A" else "Direct Brent−FX coefficient differences"
    label(MARGIN,4.4,title,size=TITLE_SIZE,weight="bold")
    sizes = [int(r["N"]) for r in results if r["outcome"] == next(iter(OUTCOMES))]
    label(right,4.4,f"N = {max(sizes)}–{min(sizes)} per outcome",ha="right")
    label(right,11.4,"Coefficient (percentage points)" if panel == "A" else "Difference (percentage points)",ha="right")
    handles = [Line2D([],[],**line_style(series)) for series in allowed]
    handles += [Patch(facecolor="#DCDCDC",edgecolor="#787878",linewidth=.7),
                Line2D([],[],color=ZERO_COLOR,linestyle=ZERO_STYLE,lw=max(.8,min_stroke))]
    entries = (["Brent","FX (CNY/USD)"] if panel == "A" else ["Brent − FX"])
    entries += ["95% pointwise HAC CI","Zero" if panel == "A" else "Zero difference"]
    legend = fig.legend(handles,entries,ncol=len(entries),loc="center left",
                        bbox_to_anchor=((LEFT-7)/width,1-11.4/HEIGHT),borderaxespad=0,
                        fontsize=NOTE_SIZE,frameon=False,handlelength=2.15,handletextpad=.55,columnspacing=1.3)

    axes = []
    for (outcome, name), top in zip(OUTCOMES.items(),TOPS,strict=True):
        rows = [r for r in results if r["outcome"] == outcome]
        label(MARGIN,top+AX_HEIGHT*.47,name,size=BODY_SIZE,weight="bold")
        ax = fig.add_axes((LEFT/width,1-(top+AX_HEIGHT)/HEIGHT,(right-LEFT)/width,AX_HEIGHT/HEIGHT))
        axes.append(ax)
        low,high = limits_for(rows)
        ax.set(xlim=(-.36,12.36),ylim=(low,high),xticks=(0,3,6,9,12))
        locator = MaxNLocator(nbins=5,steps=[1,2,2.5,5,10],min_n_ticks=3)
        tick_margin = (high-low)*.009
        ax.set_yticks([y for y in locator.tick_values(low,high) if low+tick_margin <= y <= high-tick_margin])
        ax.yaxis.set_major_formatter(FuncFormatter(
            lambda value,_: f"{value:.3f}".rstrip("0").rstrip(".").replace("-","−")))
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(False)
        ax.minorticks_off()
        ax.tick_params(top=False,right=False,length=2.3,pad=2.35,labelsize=BODY_SIZE,
                       labelbottom=(name=="CPI"))
        slug = name.lower()
        # Paint the wide FX fill first. Its boundary lines remain visible above both fills.
        for series in reversed(allowed):
            _,lower,upper = arrays(rows,series)
            color = line_style(series)["color"]
            require(low < lower.min() and high > upper.max(), f"An interval would be clipped for {name}")
            ax.fill_between(HORIZONS,lower,upper,color=tint(color,.83),linewidth=0,
                            gid=f"band-{slug}-{series}",zorder=1)
        ax.axhline(0,color=ZERO_COLOR,ls=ZERO_STYLE,lw=max(.8,min_stroke),gid=f"zero-{slug}",zorder=2)
        for series in allowed:
            value,lower,upper = arrays(rows,series)
            style = line_style(series)
            edge = tint(style["color"],.32)
            ax.plot(HORIZONS,lower,color=edge,lw=max(.7,min_stroke),gid=f"low-{slug}-{series}",zorder=3)
            ax.plot(HORIZONS,upper,color=edge,lw=max(.7,min_stroke),gid=f"high-{slug}-{series}",zorder=3)
            ax.plot(HORIZONS,value,**style,gid=f"path-{slug}-{series}",zorder=4)
    label((LEFT+right)/2,127.0,"Horizon h (months)",size=BODY_SIZE,ha="center")
    verify_text(fig,axes,legend,font)
    return fig


def verify_text(fig, axes, legend, font):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    labels = [*fig.texts,*legend.get_texts()]
    for ax in axes:
        labels.extend(ax.get_xticklabels()+ax.get_yticklabels())
    placed = []
    for item in labels:
        name = item.get_text()
        box = item.get_window_extent(renderer)
        require(item.get_fontfamily() == [font] and item.get_fontsize() in (TITLE_SIZE,BODY_SIZE,NOTE_SIZE),
                f"Unexpected typography for {name}")
        require(fig.bbox.contains(box.x0,box.y0) and fig.bbox.contains(box.x1,box.y1), f"Clipped label: {name}")
        for prev,bbox in placed:
            gap_x = min(box.x1,bbox.x1)-max(box.x0,bbox.x0)
            gap_y = min(box.y1,bbox.y1)-max(box.y0,bbox.y0)
            require(gap_x <= .1 or gap_y <= .1, f"Overlapping labels: {name} / {prev}")
        placed.append((name,box))


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path,default=HERE)
    cli.add_argument("--audit-dir",type=Path)
    cli.add_argument("--profile",choices=JOURNAL_PROFILES,default="generic")
    cli.add_argument("--submission",action="store_true")
    cli.add_argument("--panel",choices=("A","B","AB"),default="AB")
    args = cli.parse_args()
    results, covariances, sources = read_results()
    for panel in args.panel:
        with plt.rc_context():
            font = apply_style_v2(args.profile,base_size=BODY_SIZE)
            plt.rcParams.update({"figure.constrained_layout.use":False,"svg.hashsalt":f"rmb-oil-fig5-{panel}",
                                 "path.simplify":False})
            figure = draw(panel,results,args.profile,font)
            name = f"Figure_5{panel}"
            save_fig(figure,name,outdir=args.output,tiff=True,journal_profile=args.profile,
                     preview_rgb=True,submission=args.submission)
            figure.savefig(args.output/f"{name}.svg",metadata={"Date":None})
            plt.close(figure)

    with (args.output/"figure5_path_data.csv").open("w",encoding="utf-8",newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    if args.audit_dir:
        args.audit_dir.mkdir(parents=True,exist_ok=True)
        np.savez_compressed(args.audit_dir/"audited_hac_covariances.npz",**covariances)
        receipt = {"source_sha256":sources,"panel_profile":args.profile,"panel_font":font,
                   "covariance_order":["const","composite_lag1","composite_lag2",
                                       "outcome_lag1","outcome_lag2","Brent","FX"]}
        (args.audit_dir/"source_receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    print(f"Verified {len(results)} archived coefficient pairs and direct HAC contrasts.")


if __name__ == "__main__":
    main()

