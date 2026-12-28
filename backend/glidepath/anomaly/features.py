"""Describe a 160 second approach with numbers a model can compare."""

from __future__ import annotations

import numpy as np

from .data import COLUMNS

# Headings and courses say which runway was used, not how well it was flown.
IGNORED = {"selected course", "selected heading", "heading"}
USED = [i for i, (name, _) in enumerate(COLUMNS) if name not in IGNORED]
ALTITUDE = next(i for i, (name, _) in enumerate(COLUMNS) if name == "altitude")
SEGMENTS = 8
STATS = [f"part {i + 1}" for i in range(SEGMENTS)] + ["variation", "lowest", "highest"]


def feature_columns() -> np.ndarray:
    """The parameter each feature came from, used to explain a score."""
    return np.repeat(USED, len(STATS))


def features(x: np.ndarray) -> np.ndarray:
    """(n, 160, 20) approaches to (n, features).

    The mean of each 20 second part keeps the shape of the approach. Variation is measured on
    second-to-second changes, so a steady descent does not count as variation.
    """
    x = x[:, :, USED].astype(np.float32).copy()
    alt = USED.index(ALTITUDE)
    x[:, :, alt] -= x[:, -1:, alt]  # height above the end point, not above sea level
    n, rows, cols = x.shape
    parts = x.reshape(n, SEGMENTS, rows // SEGMENTS, cols).mean(axis=2)
    stats = np.concatenate(
        [
            parts,
            np.diff(x, axis=1).std(axis=1)[:, None],
            x.min(axis=1)[:, None],
            x.max(axis=1)[:, None],
        ],
        axis=1,
    )
    # Order by parameter, then statistic, to match feature_columns().
    out = stats.transpose(0, 2, 1).reshape(n, -1)
    return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0)
