"""Contemporaneous Brent and exchange-rate components and HAC matrices."""
from figure_inputs import ROOT, load, require

HORIZONS = tuple(range(13))
OUTCOMES = {
    "d_fuel_power_inflation": "Fuel",
    "d_ppi_inflation": "PPI",
    "d_cpi_inflation": "CPI",
}


def read_results():
    return load("brent_fx")
