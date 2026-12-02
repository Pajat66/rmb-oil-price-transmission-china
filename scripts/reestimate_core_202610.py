"""Reproduce the frozen core inference before fitting the October 2026 sample."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "science"))

# Preserve the environment used for the frozen matrix calculations.
for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
import pandas as pd
from scipy.stats import chi2, norm

ORIGIN_COLUMNS = ["N", "sample_start", "sample_end"]
HORIZONS = range(13)
REVISION_MONTHS = pd.to_datetime(["2026-01-01", "2026-02-01"])
QUANTITY = "import_crude_oil_qty_10k_ton"
VALUE = "import_crude_oil_value_100m_rmb"
UNIT_VALUE = "import_crude_oil_unit_price_yuan_per_kg"
IMPORT_PRICE = "dlog_import_unit_price"




def csv(frame, path):
    frame.to_csv(path, index=False, encoding="utf-8-sig", lineterminator="\n")






REFERENCE_NAMES = {
    "lp_final_coefficients.csv", "lp_bootstrap_ci.csv", "lp_cumulative_response.csv",
    "lp_joint_tests.csv", "mechanism_link1_final.csv", "phase2b_covariance_MECH1_q-1_HAC12.csv",
    "phase2b_all_lp_period_results.csv", "phase2b_all_lp_bootstrap_ci.csv",
    "phase2b_all_lp_cumulative_hac.csv", "phase2b_all_lp_cumulative_bootstrap.csv",
    "phase2b_inference_summary.csv",
}


def fit_lp(frame, core, policy, sample, case_dir):
    case_dir.mkdir()
    core.DATA = case_dir
    designs = {}
    for outcome in core.YLIST if sample == "long" else core.YLIST[:2]:
        if sample == "long":
            designs[f"PRIMARY_{outcome}"] = [core.build(frame, outcome, core.SHOCK, h) for h in HORIZONS]
        else:
            for quantity in (0, 1):
                key = f"MECH2_{outcome}_quantity{quantity}"
                designs[key] = [core.build(frame, outcome, IMPORT_PRICE, h, quantity=bool(quantity))
                                for h in HORIZONS]
    period, sensitivity, cumulative_sensitivity, cumulative = [], [], [], []
    for model, path in designs.items():
        group = "PRIMARY" if sample == "long" else "ROBUSTNESS" if model.endswith("quantity1") else "SECONDARY"
        total = np.cumsum([d["fit"].params[d["j"]] for d in path])
        for h, design in enumerate(path):
            period.append(core.result(design, model, group))
            for tag, bandwidth in [("PRIMARY", max(12, h+1)), ("HAC6_OVERLAP", max(6, h+1)),
                                   ("HAC12_PLUS_H", 12+h)]:
                result = core.hac(design["fit"], bandwidth)
                j = design["j"]
                lo, hi = result.conf_int()[j]
                sensitivity.append(dict(model=model, horizon=h, policy=tag, maxlags=bandwidth,
                                        coefficient=result.params[j], hac_se=result.bse[j], ci_low=lo,
                                        ci_high=hi, raw_p=result.pvalues[j]))
                cov = core.cov_path(path[:h+1], bandwidth)
                se = np.sqrt(cov.sum())
                if tag == "PRIMARY":
                    ones = np.ones(h+1)
                    primary_se = np.sqrt(ones @ cov @ ones)
                    cumulative.append(cumulative_row(model, h, tag, bandwidth, total[h], primary_se))
                cumulative_sensitivity.append(cumulative_row(model, h, tag, bandwidth, total[h], se))
    period, sensitivity, cumulative, cumulative_sensitivity = [
        core.adjust(pd.DataFrame(rows), grouping) for rows, grouping in [
            (period, ["model"]), (sensitivity, ["model", "policy"]),
            (cumulative, ["model"]), (cumulative_sensitivity, ["model", "policy"])]]
    cumulative = cumulative.drop(columns="policy")
    period_boot, cumulative_boot, joint, failures = [], [], [], []
    for block in core.BLOCKS:
        paths, failed = core.boot(designs, sample, block)
        failures.extend(failed)
        for model, path in paths.items():
            estimates = period.loc[period.model.eq(model)].sort_values("horizon").coefficient.to_numpy()
            cumulative_estimates = np.cumsum(estimates)
            cum_path = np.cumsum(path, axis=1)
            outcome = designs[model][0]["y"]
            for h in HORIZONS:
                keys = dict(model=model, outcome=outcome, horizon=h, block_length=block)
                period_boot.append(dict(**keys, coefficient=estimates[h], **core.interval(path[:, h], estimates[h])))
                cumulative_boot.append(dict(**keys, cumulative_effect=cumulative_estimates[h],
                                            **core.interval(cum_path[:, h], cumulative_estimates[h])))
            if sample == "long":
                joint.extend(joint_tests(path, estimates, model, outcome, block, policy))
    if failures:
        csv(pd.DataFrame(failures), case_dir / "bootstrap_failures.csv")
    return dict(period=period, cumulative=cumulative, period_boot=pd.DataFrame(period_boot),
                cumulative_boot=pd.DataFrame(cumulative_boot), sensitivity=sensitivity,
                cumulative_sensitivity=cumulative_sensitivity,
                joint=core.adjust(pd.DataFrame(joint), ["model", "block_length"]) if joint else None,
                eligibility=half_sample_eligibility(designs) if sample == "short" else None)


def cumulative_row(model, h, tag, bandwidth, estimate, se):
    critical = norm.ppf(.975)
    return dict(model=model, horizon=h, policy=tag, maxlags=bandwidth, cumulative_effect=estimate,
                hac_se=se, hac_ci_low=estimate-critical*se, hac_ci_high=estimate+critical*se,
                raw_p=2*norm.sf(abs(estimate/se)))


def joint_tests(path, estimates, model, outcome, block, policy):
    path = path[np.isfinite(path).all(axis=1)]
    for window, horizons in policy["joint_windows"].items():
        cov = np.atleast_2d(np.cov(path[:, horizons].T))
        rank = np.linalg.matrix_rank(cov)
        inv = np.linalg.pinv(cov)
        point = estimates[horizons]
        stat = float(point @ inv @ point)
        deviations = path[:, horizons] - point
        draws = np.einsum("bi,ij,bj->b", deviations, inv, deviations)
        yield dict(model=model, outcome=outcome, block_length=block, window=window,
                   horizons=",".join(map(str, horizons)), null="all listed period coefficients = 0",
                   wald_statistic=stat, covariance_rank=rank, df=len(horizons), chi2_p=float(chi2.sf(stat, rank)),
                   raw_p=(1+np.count_nonzero(draws >= stat))/(len(path)+1),
                   method="full path bootstrap covariance; centered bootstrap Wald calibration",
                   valid_draws=len(path))


def half_sample_eligibility(designs):
    rows = []
    for model, path in designs.items():
        if not model.endswith("quantity0"):
            continue
        first = path[0]["months"]
        split = first.iloc[len(first)//2-1]
        for d in path:
            left = int(d["months"].le(split).sum())
            right = len(d["months"]) - left
            rows.append(dict(model=model, horizon=d["h"], split_date=split.strftime("%Y-%m"),
                             first_half_n=left, second_half_n=right, minimum_n=60,
                             status="eligible" if min(left, right) >= 60 else "SKIPPED_PAIRED_HALF_N_BELOW60"))
    return pd.DataFrame(rows)


def fit_link1(frame, case_dir, exact=None):
    import phase2b_diagnostics as diagnostics
    from design_construction import build_link1

    design = build_link1(frame)
    if exact is None:
        csv(design["z"].loc[design["valid"]], case_dir / "phase2a75_design_SEASONAL_MECH1.csv")
    else:
        (case_dir / exact.name).write_bytes(exact.read_bytes())
    diagnostics.DATA = case_dir

    def save(rows, name, folder=case_dir):
        result = pd.DataFrame(rows)
        csv(result, folder / name)
        return result

    diagnostics.save = save
    diagnostics.link1(frame)
    link = pd.read_csv(case_dir / "mechanism_link1_final.csv")
    origin = design["months"].dt.strftime("%Y-%m")
    return link, (origin.iloc[0], origin.iloc[-1])


def revised_short(frozen_levels, old, updated, transformed):
    revised = frozen_levels.copy()
    mask = revised.month.isin(REVISION_MONTHS)
    updates = updated.set_index("month").loc[REVISION_MONTHS]
    revised.loc[mask, QUANTITY] = updates.import_quantity_kg.to_numpy() / 1e7
    revised.loc[mask, VALUE] = updates.import_value_cny.to_numpy() / 1e8
    revised.loc[mask, UNIT_VALUE] = (updates.import_value_cny / updates.import_quantity_kg).to_numpy()
    from transformation_layer import transform

    fields = [IMPORT_PRICE, "dlog_import_quantity", "dlog_import_value"]
    recomputed = transform(revised)[fields]
    np.testing.assert_allclose(recomputed.loc[~mask], old.loc[~mask, fields], **TOLERANCE, equal_nan=True)
    np.testing.assert_allclose(recomputed.loc[mask], transformed.set_index("month").loc[REVISION_MONTHS, fields],
                               **TOLERANCE, equal_nan=True)
    result = old.copy()
    result.loc[mask, fields] = recomputed.loc[mask, fields]
    if not result.loc[~mask].equals(old.loc[~mask]):
        raise ValueError("Overlap update changed a month outside Jan/Feb 2026")
    return result
