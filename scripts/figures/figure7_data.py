"""Rolling, recursive, and formal parameter-stability inputs."""
from figure_inputs import ROOT, load

OUTCOMES = {
    "d_fuel_power_inflation": "Fuel",
    "d_ppi_inflation": "PPI",
    "d_cpi_inflation": "CPI",
}
SHOCK = "dlog_oil_rmb"
HORIZONS = (0, 3, 6, 12)
FORMAL_HORIZONS = (0, 3, 6)
TESTS = {"SUP_WALD": "sup-Wald", "RECURSIVE_CUSUM": "CUSUM", "HANSEN": "Hansen"}
THRESHOLD = 0.05
KEY = ["outcome", "horizon"]


def load_figure_data():
    return load("stability")
