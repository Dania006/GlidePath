from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from glidepath.ingest.flight import HZ, spans
from glidepath.ingest.recording import Recording, RecordingError, Signal, parse_name, read_recording


def test_name_gives_tail_and_time():
    assert parse_name(Path("687200403251602.mat")) == ("687", datetime(2004, 3, 25, 16, 2))


@pytest.mark.parametrize("name", ["flight.mat", "687200413251602.mat"])
def test_bad_name_is_rejected(name):
    with pytest.raises(RecordingError):
        parse_name(Path(name))


def test_damaged_file_is_rejected(tmp_path):
    path = tmp_path / "687200403251602.mat"
    path.write_bytes(b"not a matlab file")
    with pytest.raises(RecordingError):
        read_recording(path)


def test_switches_hold_and_measurements_interpolate():
    s = Signal(np.array([0.0, 1.0]), rate=1)
    rec = Recording("a", "1", datetime(2004, 1, 1), {"S": s})
    t = np.array([0.0, 0.5, 1.0])
    assert rec.resample("S", t).tolist() == [0, 0.5, 1]
    assert rec.resample("S", t, discrete=True).tolist() == [0, 0, 1]
    assert np.isnan(rec.resample("MISSING", t)).all()


def test_spans():
    assert spans(np.array([True, False, True, True])) == [(0, 1), (2, 4)]
    assert spans(np.zeros(3, bool)) == []


def test_touchdown_and_approaches(fly):
    f = fly()
    assert len(f.approaches) == 1
    assert f.ralt[f.touchdown] < 2
    assert f.ralt[f.touchdown - 10 * HZ] > 10
    assert f.landing.reference_speed == pytest.approx(125, abs=2)
    assert f.landing.height[f.touchdown] == pytest.approx(0, abs=2)


def test_go_around_splits_the_approaches(fly):
    assert [a.landed for a in fly(go_around=True).approaches] == [False, True]
