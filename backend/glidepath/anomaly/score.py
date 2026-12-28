"""Score the last part of a recorded flight with the trained model."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np

from ..ingest.flight import HZ, Flight
from .data import COLUMNS, ROWS
from .features import features


@dataclass(frozen=True)
class Scored:
    score: float  # share of normal approaches that look more normal than this one
    reasons: list[dict]


def window(f: Flight) -> np.ndarray | None:
    """The same 160 rows by 20 parameters that NASA's labelled set uses."""
    # NASA's windows are the last 160 seconds before touchdown.
    t = f.touchdown / HZ - np.arange(ROWS)[::-1]
    if t[0] < 0:
        return None
    columns = []
    for _, name in COLUMNS:
        if name == "N2":  # NASA averaged the four engines
            values = np.mean([f.recording.resample(f"N2_{i}", t) for i in range(1, 5)], axis=0)
        else:
            values = f.recording.resample(name, t, discrete=name in ("TH", "HDGS", "CRSS"))
        columns.append(values)
    x = np.stack(columns, axis=1)
    return x if np.isfinite(x).all() else None


@dataclass
class Scorer:
    model: object
    normal_scores: np.ndarray  # sorted scores of normal approaches kept out of training

    @staticmethod
    @lru_cache
    def load(path: Path) -> Scorer:
        return joblib.load(path)

    def score(self, f: Flight) -> Scored | None:
        x = window(f)
        return None if x is None else self.score_many(x[None])[0]

    def score_many(self, x: np.ndarray) -> list[Scored]:
        rows = features(x)
        ranks = np.searchsorted(self.normal_scores, self.model.score(rows))
        columns, shares = self.model.by_column(rows)
        top = np.argsort(-shares, axis=1)[:, :3]
        return [
            Scored(
                float(rank / self.normal_scores.size),
                [
                    {"parameter": COLUMNS[columns[c]][0], "share": round(float(share[c]), 3)}
                    for c in best
                ],
            )
            for rank, share, best in zip(ranks, shares, top, strict=True)
        ]
