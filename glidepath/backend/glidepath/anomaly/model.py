"""Models that learn what a normal approach looks like, from normal approaches only."""

from __future__ import annotations

import numpy as np
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler, StandardScaler

from .features import feature_columns


class Reconstruction:
    """Compress a normal approach into a few components. A poor rebuild means it is unusual."""

    name = "reconstruction"

    def __init__(self, explained: float = 0.9) -> None:
        self.scale, self.pca = RobustScaler(quantile_range=(5, 95)), PCA(explained, random_state=0)
        self.spread = StandardScaler(with_mean=False)

    def _error(self, f: np.ndarray) -> np.ndarray:
        # Clipping stops one broken sensor from deciding everything.
        z = np.clip(self.scale.transform(f), -10, 10)
        return z - self.pca.inverse_transform(self.pca.transform(z))

    def fit(self, f: np.ndarray) -> Reconstruction:
        self.pca.fit(np.clip(self.scale.fit_transform(f), -10, 10))
        self.spread.fit(self._error(f))
        return self

    def by_feature(self, f: np.ndarray) -> np.ndarray:
        return np.clip(self.spread.transform(self._error(f)), -20, 20) ** 2

    def score(self, f: np.ndarray) -> np.ndarray:
        return self.by_feature(f).mean(axis=1)

    def by_column(self, f: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The parameters, and each one's share of every approach's score."""
        columns = np.unique(feature_columns())
        # Features are grouped by parameter, so each block of them belongs to one.
        per = self.by_feature(f).reshape(len(f), columns.size, -1).mean(axis=2)
        return columns, per / np.maximum(per.sum(axis=1, keepdims=True), 1e-12)


class Forest:
    """Isolation forest: unusual approaches are easy to separate with random splits."""

    name = "isolation forest"

    def __init__(self) -> None:
        self.model = IsolationForest(n_estimators=300, max_samples=2048, random_state=0, n_jobs=-1)

    def fit(self, f: np.ndarray) -> Forest:
        self.model.fit(f)
        return self

    def score(self, f: np.ndarray) -> np.ndarray:
        return -self.model.score_samples(f)
