"""Data coverage, eligibility and distribution plotting inputs."""
from typing import NamedTuple
import numpy as np
from figure_inputs import load, require

class Track(NamedTuple):
    label: str
    states: np.ndarray
    accent: str | None = None

    @property
    def n(self):
        return int(np.isin(self.states, ("available", "eligible")).sum())


def read_coverage(root):
    return load("coverage", {"Track": Track})
