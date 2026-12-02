"""Import unit-value coefficients, running sums and bootstrap paths."""
import pandas as pd
from figure_inputs import ROOT, load

HORIZONS = list(range(13))
OUTCOMES = {"B": "d_fuel_power_inflation", "C": "d_ppi_inflation"}


def load_figure_data():
    return load("customs_links")


def figure_source(rows):
    """Compact full-precision values used in the graphics and sample verification."""
    lag_fields = ["model", "scenario", "record_type", "term", "lag", "N", "sample_start",
                  "sample_end", "sample_hash", "design_sha256", "coefficient", "hac_ci_low",
                  "hac_ci_high", "maxlags", "running_sum"]
    lp_fields = ["model", "scenario", "response_type", "horizon", "N", "sample_start",
                 "sample_end", "response_end", "sample_hash", "design_sha256", "estimate",
                 "bootstrap_ci_low", "bootstrap_ci_high", "block_length", "valid_draws",
                 "bootstrap_se", "fdr_q", "holm_p"]
    lag = rows["A"][lag_fields].rename(columns={
        "coefficient": "estimate", "hac_ci_low": "ci_low", "hac_ci_high": "ci_high",
    }).assign(panel="A", ci_method="Newey–West HAC")
    lp = pd.concat([rows[panel][lp_fields].assign(panel=panel) for panel in OUTCOMES])
    lp = lp.rename(columns={"bootstrap_ci_low": "ci_low", "bootstrap_ci_high": "ci_high"})
    combined = pd.concat([lag, lp.assign(ci_method="MBB percentile")], ignore_index=True)
    return combined[["panel", "model", "scenario", "estimate", "ci_low", "ci_high", "ci_method",
                     *combined.columns.drop(["panel", "model", "scenario", "estimate",
                                              "ci_low", "ci_high", "ci_method"])]]
