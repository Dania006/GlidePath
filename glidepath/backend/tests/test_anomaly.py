import numpy as np

from glidepath.anomaly.data import COLUMNS, ROWS
from glidepath.anomaly.features import feature_columns, features
from glidepath.anomaly.model import Forest, Reconstruction


def approaches(n, seed=0):
    rng = np.random.default_rng(seed)
    base = np.linspace(1, 0, ROWS)[None, :, None] * np.arange(1, 21)
    return (base * rng.normal(1, 0.05, (n, 1, 20)) + rng.normal(0, 0.05, (n, ROWS, 20))).astype(
        np.float32
    )


def test_one_column_label_per_feature():
    assert features(approaches(2)).shape == (2, feature_columns().size)


def test_airport_elevation_does_not_matter():
    x = approaches(3)
    high = x.copy()
    high[:, :, 3] += 5000
    np.testing.assert_allclose(features(x), features(high), atol=1e-2)


def test_unusual_approaches_score_higher_and_are_explained():
    normal, odd = approaches(400), approaches(20, seed=1)
    odd[:, 40:80, 4] += 3  # airspeed
    model = Reconstruction().fit(features(normal))
    assert model.score(features(odd)).min() > np.median(model.score(features(normal)))
    columns, shares = model.by_column(features(odd))
    assert {COLUMNS[columns[i]][0] for i in shares.argmax(axis=1)} == {"airspeed"}
    np.testing.assert_allclose(shares.sum(axis=1), 1, rtol=1e-3)


def test_forest_separates_broad_changes():
    normal, odd = approaches(400), approaches(20, seed=1)
    odd[:, 40:80] += 5
    model = Forest().fit(features(normal))
    assert model.score(features(odd)).min() > np.median(model.score(features(normal)))
