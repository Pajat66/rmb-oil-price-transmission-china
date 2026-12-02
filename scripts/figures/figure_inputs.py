"""Read the October 2026 plotting inputs from JSON and NPZ without pickle."""
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "figures/data"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(name, types=None):
    """Restore the explicitly typed inputs consumed by the figure renderers."""
    classes = types or {}
    spec = DATA / f"{name}.json"
    metadata = json.loads(spec.read_text(encoding="utf-8"))
    npz = spec.with_suffix(".npz")
    if npz.is_file():
        with np.load(npz, allow_pickle=False) as arrays:
            return decode(metadata, dict(arrays), classes)
    return decode(metadata, {}, classes)


def decode(node, arrays, classes):
    if isinstance(node, list):
        return [decode(value, arrays, classes) for value in node]
    if not isinstance(node, dict):
        return node
    type_name, x = node["kind"], node["value"]
    if type_name == "array":
        return arrays[x]
    if type_name == "mapping":
        return {decode(k, arrays, classes): decode(v, arrays, classes) for k, v in x}
    if type_name == "tuple":
        return tuple(decode(x, arrays, classes))
    if type_name == "datetime_index":
        return pd.DatetimeIndex(x[0], freq=x[1])
    if type_name == "timestamp":
        return pd.Timestamp(x)
    if type_name == "table":
        values = {column: decode(entries, arrays, classes) for column, entries in x["columns"]}
        frame = pd.DataFrame(values, index=decode(x["index"], arrays, classes))
        for column, dtype in x["dtypes"]:
            frame[column] = frame[column].astype(dtype)
        return frame
    if type_name == "nan":
        return float("nan")
    if type_name == "infinity":
        return float(x)
    return classes[type_name](*decode(x, arrays, classes))
