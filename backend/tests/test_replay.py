import gzip
import json

import numpy as np

from glidepath.anomaly.data import COLUMNS, ROWS
from glidepath.detection.rules import detect
from glidepath.ingest.approach_set import Meta, build_approach
from glidepath.pipeline import replay_payload


def replay(flight):
    return json.loads(gzip.decompress(replay_payload(flight)))


def test_replay_shows_the_engine_speed_that_the_finding_reports(fly):
    f = fly(engine_out=1)
    finding = next(e for e in detect(f) if e.rule == "engine_shutdown")
    body = replay(f)
    at = round(finding.peak_at) - body["start"]
    assert body["channels"]["n2_1"][at] == round(finding.value)
    for other in ("n2_2", "n2_3", "n2_4"):
        assert body["channels"][other][at] > 80


def test_nasa_approach_only_has_the_average_engine_speed():
    x = np.ones((ROWS, len(COLUMNS)))
    names = [name for _, name in COLUMNS]
    x[:, names.index("BAL1")] = 841 + np.maximum(np.linspace(1730, -20, ROWS), -20)
    x[:, names.index("CAS")] = 125
    x[:, names.index("N2")] = 70
    meta = Meta("687200403251602", "KAZO", "KMSP", "30R", 0)
    channels = replay(build_approach(x, meta))["channels"]
    assert set(channels["n2"]) == {70}
    assert not any(name.startswith("n2_") for name in channels)
