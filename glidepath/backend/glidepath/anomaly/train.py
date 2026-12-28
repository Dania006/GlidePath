"""Train the anomaly model on NASA's labelled approaches and measure it honestly.

Whole aircraft are held out, so the test shows how the model does on aircraft it has never seen.
The anomaly models see normal approaches only. Labels are used to measure them, not to teach them.
"""

from __future__ import annotations

import logging
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, confusion_matrix, roc_auc_score

from ..ingest.approach_set import read_meta
from .data import CLASSES, load
from .features import features
from .model import Forest, Reconstruction
from .score import Scorer

log = logging.getLogger("glidepath.train")
FALSE_ALARMS = 0.05


def split(tails: np.ndarray, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Masks for training (60%), choosing (15%) and testing (25%), by aircraft."""
    names = np.random.default_rng(seed).permutation(np.unique(tails))
    a, b = int(0.6 * names.size), int(0.75 * names.size)
    return tuple(np.isin(tails, part) for part in (names[:a], names[a:b], names[b:]))


def measure(score: np.ndarray, y: np.ndarray, threshold: float) -> dict:
    flagged = score > threshold
    return {
        "auc": round(float(roc_auc_score(y > 0, score)), 3),
        "average_precision": round(float(average_precision_score(y > 0, score)), 3),
        "false_alarms": round(float(flagged[y == 0].mean()), 3),
        "found": round(float(flagged[y > 0].mean()), 3),
        "found_by_class": {
            CLASSES[c]: round(float(flagged[y == c].mean()), 3) for c in (1, 2, 3) if (y == c).any()
        },
        "auc_by_class": {
            CLASSES[c]: round(float(roc_auc_score(y[keep] > 0, score[keep])), 3)
            for c in (1, 2, 3)
            if (keep := (y == 0) | (y == c)).any() and (y == c).any()
        },
    }


def train(dataset: Path, out: Path, meta_path: Path) -> dict:
    x, y = load(dataset)
    tails = np.array([m.flight_id[:3] for m in read_meta(meta_path)])
    f = np.concatenate([features(x[i : i + 5000]) for i in range(0, len(x), 5000)])
    del x
    fit, choose, test = split(tails)
    normal = f[fit & (y == 0)]
    log.info("training on %d normal approaches", len(normal))

    models, results = [Reconstruction(), Forest()], []
    for m in models:
        m.fit(normal)
        held_out = m.score(f[choose])
        # The threshold comes from the choosing set, never from the test set.
        threshold = float(np.quantile(held_out[y[choose] == 0], 1 - FALSE_ALARMS))
        picked = float(average_precision_score(y[choose] > 0, held_out))
        results.append(
            {"name": m.name, "chosen_on": round(picked, 3)}
            | measure(m.score(f[test]), y[test], threshold)
        )
        log.info("%s", results[-1])

    # The dashboard has to explain a score, which only the reconstruction model can do.
    deployed = models[0]
    normal_scores = np.sort(deployed.score(f[choose & (y == 0)]))
    joblib.dump(Scorer(deployed, normal_scores), out, compress=3)

    # A model that does see the labels shows how much there is to gain from labelling.
    supervised = HistGradientBoostingClassifier(
        max_iter=200, learning_rate=0.1, class_weight="balanced", random_state=0
    ).fit(f[fit], y[fit])
    guess = supervised.predict(f[test])
    table = confusion_matrix(y[test], guess, labels=range(4))
    return {
        "dataset": {
            "approaches": int(len(y)),
            "aircraft": int(np.unique(tails).size),
            "classes": {CLASSES[c]: int((y == c).sum()) for c in range(4)},
            "train": int(fit.sum()), "choose": int(choose.sum()), "test": int(test.sum()),
            "test_aircraft": sorted(np.unique(tails[test]).tolist()),
        },
        "deployed": deployed.name,
        "chance_precision": round(float((y[test] > 0).mean()), 3),
        "models": results,
        "supervised": {
            "name": "gradient boosting",
            "recall": {CLASSES[c]: round(float(table[c, c] / table[c].sum()), 3) for c in range(4)},
            "precision": {
                CLASSES[c]: round(float(table[c, c] / max(table[:, c].sum(), 1)), 3)
                for c in range(4)
            },
            "confusion": table.tolist(),
        },
    }  # fmt: skip
