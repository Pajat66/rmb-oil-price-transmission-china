"""October 2026 prespecified extensions using the original Phase 2B kernels."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/science"))
for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
import pandas as pd
from scipy.stats import norm
import statsmodels.api as sm
from statsmodels.stats.outliers_influence import variance_inflation_factor

PAIR_LABELS = ("Fuel minus PPI", "Fuel minus CPI", "PPI minus CPI")
PAIRS = ((0, 1), (0, 2), (1, 2))
NAMES = ("Fuel", "PPI", "CPI")
BASIS = ("symmetric", "rise", "fall", "rise_minus_fall")




def require(condition, message):
    if not condition:
        raise ValueError(message)


def write(frame, path):
    frame.to_csv(path, encoding="utf-8-sig", index=False, lineterminator="\n")


def close(a, b, message):
    np.testing.assert_allclose(a, b, rtol=2e-9, atol=2e-12, equal_nan=True, err_msg=message)




def read_months(path, span):
    frame = pd.read_csv(path, parse_dates=["month"])
    require(pd.DatetimeIndex(frame.month).equals(pd.date_range(*span, freq="MS")), f"Missing months in {path}")
    return frame


def eligible_dates(months, h, windows):
    date = months.dt.to_period("M")
    intersects = np.zeros(len(months), dtype=bool)
    for start, end in windows:
        intersects |= ((date - 3 <= pd.Period(end, freq="M")) &
                       (date + h >= pd.Period(start, freq="M"))).to_numpy()
    return ~intersects


def design_subset(original, mask, split):
    valid = original["valid"] & mask
    z = original["z"].loc[valid]
    x = z[original["cols"]].to_numpy(float)
    terms = list(original["cols"])
    if split:
        current = x[:, 1]
        pos, neg = np.maximum(current, 0), np.minimum(current, 0)
        require(np.array_equal(pos + neg, current), "x_pos + x_neg must recover the observed signed shock")
        x = np.column_stack((x[:, 0], pos, neg, x[:, 2:]))
        terms = [terms[0], "x_pos", "x_neg", *terms[2:]]
    y = z.response.to_numpy(float)
    require(np.isfinite(x).all() and np.isfinite(y).all() and len(x) > x.shape[1]
            and np.linalg.matrix_rank(x) == x.shape[1], f"Rank or sample failure: {original['y']} h={original['h']}")
    return dict(original, valid=valid, X=x, Y=y, cols=terms, months=z.month, fit=sm.OLS(y, x).fit())


def construct(long, plan):
    from design_construction import build_design
    spec = plan["sample"]
    designs, masks = {}, []
    base = {outcome: [build_design(long, outcome, spec["shock"], h) for h in spec["horizons"]]
            for outcome in spec["outcomes"]}
    baseline = "full_sample"
    scenarios = {baseline: [], **plan["A"]["scenarios"]}
    boot_designs = {}
    diagnostics = []
    for scenario, windows in scenarios.items():
        designs[scenario] = {}
        for outcome, paths in base.items():
            selected = [design_subset(d, eligible_dates(long.month, d["h"], windows), False) for d in paths]
            designs[scenario][outcome] = selected
            boot_designs[design_key(scenario, outcome, "symmetric")] = selected

        for h in spec["horizons"]:
            common = designs[scenario][spec["outcomes"][0]][h]
            mask = common["valid"]
            require(all(np.array_equal(mask, path[h]["valid"]) for path in designs[scenario].values()),
                    f"Outcomes do not share origin months: {scenario}, h={h}")
            removed = base[spec["outcomes"][0]][h]["valid"] & ~mask
            masks.append(dict(scenario=scenario, horizon=h, N=int(mask.sum()), excluded_N=int(removed.sum()),
                              start=common["months"].min().strftime("%Y-%m"),
                              end=common["months"].max().strftime("%Y-%m"),
                              origin_sha256=sha256("|".join(common["months"].dt.strftime("%Y-%m")).encode()).hexdigest(),
                              excluded_shock_origins=";".join(long.month.loc[removed].dt.strftime("%Y-%m"))))
    asymmetric = {}
    for outcome, paths in base.items():
        expanded = [design_subset(d, np.ones(len(long), dtype=bool), True) for d in paths]
        for d, restricted in zip(expanded, designs[baseline][outcome]):
            require(np.array_equal(d["valid"], restricted["valid"]) and np.array_equal(d["Y"], restricted["Y"]),
                    "Same-sample nesting failed")
            require(np.array_equal(d["X"][:, 1] + d["X"][:, 2], restricted["X"][:, 1]) and
                    np.array_equal(d["X"][:, 3:], restricted["X"][:, 2:]), "The remaining LP controls changed")
            x = d["X"]
            z = x[:, 1:]
            sd = z.std(axis=0, ddof=1)
            require((sd > 0).all(), f"Constant asymmetry regressor: {outcome}")
            diagnostics.append(dict(outcome=outcome, horizon=d["h"], N=len(x), N_symmetric=len(restricted["X"]),
                                    positive_N=int((x[:, 1] > 0).sum()), negative_N=int((x[:, 2] < 0).sum()),
                                    zero_N=int(((x[:, 1] == 0) & (x[:, 2] == 0)).sum()),
                                    columns=x.shape[1], rank=np.linalg.matrix_rank(x),
                                    standardized_condition_number=np.linalg.cond((z-z.mean(axis=0))/sd),
                                    vif_rise=variance_inflation_factor(x, 1),
                                    vif_fall=variance_inflation_factor(x, 2),
                                    symmetric_rss=restricted["fit"].ssr, asymmetric_rss=d["fit"].ssr))
            require(d["fit"].ssr <= restricted["fit"].ssr + 1e-9, "Nested fit RSS increased")
        asymmetric[outcome] = expanded
        for branch, j in [("rise", 1), ("fall", 2)]:
            boot_designs[design_key(baseline, outcome, branch)] = [dict(d, j=j) for d in expanded]
    return designs, asymmetric, boot_designs, pd.DataFrame(masks), pd.DataFrame(diagnostics)


def design_key(scenario, outcome, component):
    return f"{scenario}__{outcome}__{component}"


def point_series(path, terms):
    return np.array([d["fit"].params[terms[0][0]] if len(terms) == 1
                     else sum(w*d["fit"].params[j] for j, w in terms) for d in path])


def hac_rows(path, horizon, terms, estimate, cumulative, core):
    h = horizon
    included = path[:h+1] if cumulative else path[h:h+1]
    selected = [dict(d, j=j) for j, _ in terms for d in included]
    weights = np.repeat([w for _, w in terms], len(included))
    for tag, bandwidth in [("PRIMARY", max(12, h+1)), ("HAC6_OVERLAP", max(6, h+1)), ("HAC12_PLUS_H", 12+h)]:
        cov = core.cov_path(selected, bandwidth)
        variance = float(weights @ cov @ weights)
        require(np.isfinite(variance) and variance > 0, f"HAC variance invalid: {path[h]['y']} h={h}")
        se = np.sqrt(variance)
        half = norm.ppf(.975)*se
        yield dict(hac_policy=tag, maxlags=bandwidth, estimate=float(estimate),
                   hac_se=se, hac_ci_low=estimate-half, hac_ci_high=estimate+half,
                   hac_raw_p=2*norm.sf(abs(estimate/se)))


def intervals(designs, asymmetric, simulated, plan, core):
    period, inference, windows, hierarchy, sign_hierarchy = [], [], [], [], []
    highlights = plan["sample"]["main_horizons"]
    original_policy = json.loads((ROOT / "config/phase2b_prespecified_inference_policy.json").read_text())
    from reestimate_core_202610 import joint_tests

    for scenario, equations in designs.items():
        for outcome, symmetric in equations.items():
            alternatives = [("symmetric", symmetric, [(1, 1)])]
            if scenario == "full_sample":
                alternatives.extend((component, asymmetric[outcome], terms) for component, terms in
                                    [("rise", [(1, 1)]), ("fall", [(2, 1)]),
                                     ("rise_minus_fall", [(1, 1), (2, -1)])])
            for component, path, terms in alternatives:
                points = point_series(path, terms)
                for block, block_paths in simulated.items():
                    if component == "rise_minus_fall":
                        draws = (block_paths[design_key(scenario, outcome, "rise")]
                                 - block_paths[design_key(scenario, outcome, "fall")])
                    else:
                        draws = block_paths[design_key(scenario, outcome, component)]
                    if component == "symmetric":
                        windows.extend(dict(scenario=scenario, **entry) for entry in
                                       joint_tests(draws, points, f"PRIMARY_{outcome}", outcome, block, original_policy))
                    for form, betas, paths in [
                            ("period", points, draws), ("cumulative", points.cumsum(), draws.cumsum(axis=1))]:
                        for h, estimate in enumerate(betas):
                            N = len(path[h]["X"])
                            keys = dict(scenario=scenario, outcome=outcome, component=component,
                                        response_type=form, horizon=h, N=N)
                            interval = core.interval(paths[:, h], estimate)
                            inference.append(dict(**keys, block_length=block, estimate=estimate, **interval))
                            if block == core.BLOCKS[0]:
                                period.extend(dict(**keys, **result) for result in
                                              hac_rows(path, h, terms, estimate, form == "cumulative", core))
        # Difference paths use one common bootstrap draw at each horizon.
        branches = ("symmetric", "rise", "fall") if scenario == "full_sample" else ("symmetric",)
        for branch in branches:
            source = equations if branch == "symmetric" else asymmetric
            j = 2 if branch == "fall" else 1
            for block, block_paths in simulated.items():
                for (left, right), label in zip(PAIRS, PAIR_LABELS):
                    outcome_a, outcome_b = [plan["sample"]["outcomes"][i] for i in (left, right)]
                    a, b = source[outcome_a], source[outcome_b]
                    p = (point_series(a, [(j, 1)]) - point_series(b, [(j, 1)])).cumsum()
                    draw = (block_paths[design_key(scenario, outcome_a, branch)] -
                            block_paths[design_key(scenario, outcome_b, branch)]).cumsum(axis=1)
                    for h in highlights:
                        record = dict(scenario=scenario, component=branch, contrast=label, horizon=h,
                                      N=len(a[h]["X"]), block_length=block, estimate=p[h],
                                      **core.interval(draw[:, h], p[h]))
                        (hierarchy if branch == "symmetric" else sign_hierarchy).append(record)
    hac = pd.DataFrame(period)
    hh = hac.component.eq("symmetric")
    hac.loc[hh, ["fdr_q", "holm_p"]] = core.adjust(
        hac.loc[hh], ["scenario", "outcome", "response_type", "hac_policy"], "hac_raw_p")[["fdr_q", "holm_p"]]
    bootstrap = pd.DataFrame(inference)
    bootstrap["family"] = ""
    main = (bootstrap.component.eq("rise_minus_fall") & bootstrap.response_type.eq("cumulative") &
            bootstrap.horizon.isin(highlights))
    secondary = bootstrap.component.eq("rise_minus_fall") & bootstrap.response_type.eq("period")
    bootstrap.loc[main, "family"] = "cumulative_asymmetry_9"
    bootstrap.loc[secondary, "family"] = "period_asymmetry_39"
    for sel, expected_size in [(main, 9), (secondary, 39)]:
        require(bootstrap.loc[sel].groupby("block_length").size().eq(expected_size).all(), "Asymmetry family incomplete")
        q = core.adjust(bootstrap.loc[sel], ["block_length"], "bootstrap_p")
        bootstrap.loc[sel, ["fdr_q", "holm_p"]] = q[["fdr_q", "holm_p"]]
    hierarchy = core.adjust(pd.DataFrame(hierarchy), ["scenario", "block_length"], "bootstrap_p")
    sign_hierarchy = core.adjust(pd.DataFrame(sign_hierarchy), ["component", "block_length"], "bootstrap_p")
    windows = core.adjust(pd.DataFrame(windows), ["scenario", "model", "block_length"])
    return hac, bootstrap, windows, hierarchy, sign_hierarchy


def link1(short, plan, core):
    from design_construction import build_link1
    from phase15_common import calendar_lag

    base = build_link1(short)
    output = []
    for q in (-1, 0, 1):
        calendar = base["z"].copy()
        size = q + 1
        names = [f"dlog_import_quantity_lag{i}" for i in range(size)]
        for i, name in enumerate(names):
            calendar[name] = calendar_lag(short, "dlog_import_quantity", i)
        cols = [*base["cols"], *names]
        case = {"full_sample": [], **plan["link1_exploratory"]["omit"]}
        for scenario, drop in case.items():
            valid = base["valid"] & ~calendar.month.dt.strftime("%Y-%m").isin(drop).to_numpy()
            require(int(base["valid"].sum() - valid.sum()) == len(drop), "Link1 omitted months differ from plan")
            selected = calendar.loc[valid]
            x = selected[cols].to_numpy(float)
            y = selected[base["y"]].to_numpy(float)
            require(np.isfinite(x).all() and np.isfinite(y).all() and len(x) > x.shape[1]
                    and np.linalg.matrix_rank(x) == x.shape[1], f"Unusable Link1 matrix: {scenario}, q={q}")
            fit = sm.OLS(y, x).fit()
            design = dict(base, valid=valid, X=x, Y=y, fit=fit, cols=cols)
            oil = [dict(design, j=i) for i in range(1, 5)]
            effect = fit.params[1:5].sum()
            for l in plan["link1_exploratory"]["bandwidths"]:
                v = core.cov_path(oil, l)
                se = np.sqrt(np.ones(4)@v@np.ones(4))
                if not drop:
                    close(v, core.hac(fit, l).cov_params()[1:5, 1:5], "Calendar HAC reproduces contiguous Link1 HAC")
                gap = norm.ppf(.975)*se
                output.append(dict(scenario=scenario, removed_months=";".join(drop), quantity_order=q, bandwidth=l,
                                   N=len(selected), estimate=effect, hac_se=se, ci_low=effect-gap, ci_high=effect+gap,
                                   contains_one=effect-gap <= 1 <= effect+gap,
                                   month_hash=sha256("|".join(selected.month.dt.strftime("%Y-%m")).encode()).hexdigest(),
                                   analysis_role="FULL_SAMPLE_REFERENCE" if not drop else "EXPLORATORY_INFLUENCE"))
    return pd.DataFrame(output)

