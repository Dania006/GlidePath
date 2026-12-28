"""NASA's curated set of about 99,000 labelled final approaches.

Each approach is 160 rows, one per second, by 20 parameters. The classes are nominal, speed
high, path high and flaps set late. Source: https://c3.ndc.nasa.gov/dashlink/resources/1018/
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

CLASSES = ("nominal", "speed high", "path high", "flaps late")
# Column order from NASA's documentation, with the matching names in the recordings.
COLUMNS = (
    ("left aileron", "AIL_1"), ("right aileron", "AIL_2"), ("angle of attack", "AOAC"),
    ("altitude", "BAL1"), ("airspeed", "CAS"), ("selected course", "CRSS"),
    ("drift angle", "DA"), ("elevator", "ELEV_1"), ("flaps", "FLAP"), ("glideslope", "GLS"),
    ("selected heading", "HDGS"), ("localizer", "LOC"), ("engine speed", "N2"),
    ("total pressure", "PT"), ("pitch", "PTCH"), ("roll", "ROLL"), ("rudder", "RUDD"),
    ("heading", "TH"), ("vertical acceleration", "VRTG"), ("wind speed", "WS"),
)  # fmt: skip
ROWS = 160


def load(path: Path) -> tuple[np.ndarray, np.ndarray]:
    with np.load(path, allow_pickle=False) as z:
        x, y = z["data"], z["label"]
    if x.shape[1:] != (ROWS, len(COLUMNS)):
        raise ValueError(f"expected (n, {ROWS}, {len(COLUMNS)}) values, got {x.shape}")
    return x.astype(np.float32), y.astype(int).ravel()
