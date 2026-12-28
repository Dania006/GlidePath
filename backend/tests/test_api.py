"""These tests need PostgreSQL. Set GLIDEPATH_TEST_DATABASE_URL to run them."""

import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from alembic.command import downgrade, upgrade
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from glidepath import db, pipeline
from glidepath.ingest.simulate import Plan, simulate
from glidepath.settings import get_settings

URL = os.environ.get("GLIDEPATH_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="GLIDEPATH_TEST_DATABASE_URL is not set")

CLEAN, HARD, BROKEN = "687200403251602", "687200404251602", "688200403251602"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    os.environ |= {"GLIDEPATH_DATABASE_URL": URL, "GLIDEPATH_REVIEW_KEY": "secret"}
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    config = Config(Path(__file__).parents[1] / "alembic.ini")
    downgrade(config, "base")
    upgrade(config, "head")

    folder = tmp_path_factory.mktemp("api")
    paths = [
        simulate(folder / f"{CLEAN}.mat"),
        simulate(folder / f"{HARD}.mat", Plan(touchdown_g=2.3, bank=12)),
        folder / f"{BROKEN}.mat",
    ]
    paths[2].write_bytes(b"broken")
    list(pipeline.run(paths, "simulated", workers=2))

    from glidepath.api import app

    with TestClient(app) as c:
        c.paths = paths
        yield c


def test_riskiest_flight_comes_first(client):
    page = client.get("/api/flights").json()
    assert page["total"] == 2
    assert [f["id"] for f in page["flights"]] == [HARD, CLEAN]
    assert page["flights"][1]["events"] == []


def test_filters(client):
    def ids(**params):
        return [f["id"] for f in client.get("/api/flights", params=params).json()["flights"]]

    assert ids(rule="hard_landing") == [HARD]
    assert ids(rule="approach_bank", severity="high") == []
    assert ids(stable=True) == [CLEAN]
    assert ids(tail="999") == []


def test_replay_data(client):
    r = client.get(f"/api/flights/{HARD}/series")
    assert r.headers["content-encoding"] == "gzip"
    channels = r.json()["channels"]
    assert len({len(v) for v in channels.values()}) == 1
    assert max(channels["g"]) == 2.3
    plain = client.get(f"/api/flights/{HARD}/series", headers={"accept-encoding": "identity"})
    assert plain.json() == r.json()


def test_profiles_end_at_the_runway(client):
    rows = client.get("/api/profiles").json()["profiles"]
    assert {r["id"] for r in rows} == {HARD, CLEAN}
    for r in rows:
        assert r["heights"][0] < 5
        assert r["heights"][:20] == sorted(r["heights"][:20])


def test_overview_counts(client):
    o = client.get("/api/overview").json()
    assert (o["flights"], o["stable"], o["simulated"], o["failures"]) == (2, 1, 2, 1)
    assert o["with_high_events"] == 1
    assert [m["flights"] for m in o["by_month"]] == [1, 1]


def test_review_needs_the_key_and_survives_a_second_run(client):
    event = client.get(f"/api/flights/{HARD}").json()["events"][-1]
    url, body = f"/api/events/{event['id']}", {"review": "confirmed", "note": "Inspect the gear."}
    assert client.patch(url, json=body).status_code == 401
    assert client.patch(url, json=body, headers={"x-review-key": "secret"}).status_code == 200

    list(pipeline.run([client.paths[1]], "simulated", workers=1))
    again = client.get(f"/api/flights/{HARD}").json()["events"][-1]
    assert (again["review"], again["review_note"]) == ("confirmed", "Inspect the gear.")
    assert client.get("/api/overview").json()["flights"] == 2


def test_failures_are_recorded(client):
    with Session(db.get_engine()) as s:
        assert "not a readable MATLAB file" in s.scalar(select(db.IngestFailure.reason))


def test_missing_things_are_404(client):
    for url in ("/api/flights/nope", "/api/flights/nope/series", "/api/model"):
        assert client.get(url).status_code == 404


def test_health_and_metrics(client):
    assert client.get("/api/health").json()["status"] == "ok"
    assert "glidepath_requests_total" in client.get("/metrics").text


def test_payload_is_plain_gzipped_json(client):
    with Session(db.get_engine()) as s:
        assert "channels" in json.loads(gzip.decompress(s.get(db.Series, CLEAN).payload))


def test_api_runs_without_the_analysis_packages():
    heavy = "numpy", "scipy", "sklearn", "joblib"
    code = f"import sys, glidepath.api; print([m for m in {heavy} if m in sys.modules])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
