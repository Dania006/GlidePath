import numpy as np

from glidepath.airports import by_icao
from glidepath.anomaly.data import COLUMNS, ROWS
from glidepath.detection.rules import detect
from glidepath.ingest.approach_set import (
    Meta,
    build_approach,
    runway_elevation,
    unreliable_guidance,
)

COLUMN = {name: i for i, (_, name) in enumerate(COLUMNS)}
META = Meta("687200403251602", "KAZO", "KMSP", "30R", 0)


def approach(**changes):
    """A steady approach to Minneapolis at 125 knots and 650 ft/min."""
    x = np.zeros((ROWS, len(COLUMNS)))
    height = np.maximum(np.linspace(1730, -20, ROWS), -20)
    x[:, COLUMN["BAL1"]] = by_icao()["KMSP"].elevation + height
    x[:, COLUMN["CAS"]] = 125
    x[:, COLUMN["FLAP"]] = 3700
    x[:, COLUMN["VRTG"]] = 1
    # A signal that never changes is treated as a dead receiver.
    x[:, COLUMN["GLS"]] = x[:, COLUMN["LOC"]] = 0.001 * np.sin(np.arange(ROWS))
    for name, change in changes.items():
        x[:, COLUMN[name]] = change(height, x[:, COLUMN[name]])
    return {e.rule: e for e in detect(build_approach(x, META))}


def test_steady_approach_is_quiet():
    assert approach() == {}


def test_nasa_classes_map_to_rules():
    fast = approach(CAS=lambda h, v: np.where(h > 600, 150, v))
    assert fast["approach_fast"].severity == "high"
    assert "unstable_approach" not in fast

    high = approach(GLS=lambda h, v: np.where(h > 700, 0.2, v))
    assert high["approach_glideslope"].detail == "above"

    late = approach(FLAP=lambda h, v: np.where(h > 450, 3000, v))
    assert late["late_flaps"].severity == "high"
    assert late["unstable_approach"].detail == "flaps"


def test_wrong_altimeter_setting_falls_back_to_the_landing():
    published = by_icao()["KMSP"].elevation
    assert runway_elevation(np.full(10, published - 28), "KMSP") == published
    assert runway_elevation(np.full(10, published + 500), "KMSP") == published + 528
    assert runway_elevation(np.full(10, 100.0), "nowhere") == 128


def test_runway_where_everyone_is_off_the_glideslope_has_no_glideslope():
    x = np.zeros((80, ROWS, len(COLUMNS)))
    x[:40, 100:, COLUMN["GLS"]] = -0.3  # every landing on one runway
    x[40:43, 100:, COLUMN["GLS"]] = -0.3  # a few landings on the other
    metas = [Meta(str(i), "KMSP", "KGRB" if i < 40 else "KMSP", "24", 0) for i in range(80)]
    assert unreliable_guidance(x, metas) == {("KGRB", "24"): {"gls"}}
