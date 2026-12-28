from itertools import count

import pytest

from glidepath.ingest.flight import build_flight
from glidepath.ingest.recording import read_recording
from glidepath.ingest.simulate import Plan, simulate


@pytest.fixture(scope="session")
def fly(tmp_path_factory):
    """Simulate a flight with the given faults, and return it as the pipeline would see it."""
    folder, number = tmp_path_factory.mktemp("flights"), count()

    def _fly(**faults):
        path = folder / f"687200403{next(number):02d}1602.mat".replace("0300", "0331")
        return build_flight(read_recording(simulate(path, Plan(**faults))))

    return _fly
