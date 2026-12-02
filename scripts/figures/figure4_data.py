"""Cumulative response and paired-difference bootstrap draws."""
from dataclasses import dataclass
import numpy as np
from figure_inputs import ROOT, load, require

DRAWS = 5000
HORIZONS = (3, 6, 12)


@dataclass(frozen=True)
class Distribution:
    panel: str
    label: str
    series: str
    horizon: int
    n: int
    sample_hash: str
    estimate: float
    lower: float
    upper: float
    bootstrap_p: float
    raw_p: float
    q: float
    holm_p: float
    draws: np.ndarray

    @property
    def bootstrap_se(self):
        return float(np.std(self.draws, ddof=1))

    @property
    def bandwidth(self):
        return self.bootstrap_se * len(self.draws)**(-1/5)


def read_distributions():
    return load("bootstrap_distributions", {"Distribution": Distribution})
