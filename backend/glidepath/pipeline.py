"""Process recordings in parallel and store the results."""

from __future__ import annotations

import gzip
import json
import logging
import os
from collections.abc import Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC
from pathlib import Path

import numpy as np
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from . import db
from .airports import by_icao, nearest
from .anomaly.data import CLASSES, load
from .anomaly.score import Scored, Scorer
from .detection.rules import Event, detect
from .ingest.approach_set import Meta, build_approach, read_meta, unreliable_guidance
from .ingest.flight import HZ, Flight, build_flight
from .ingest.recording import RecordingError, read_recording

log = logging.getLogger("glidepath.pipeline")

# Replay channels and the decimals worth keeping.
CHANNELS = {
    "alt": 0, "ralt": 0, "cas": 0, "gs": 0, "vs": 0, "g": 2, "pitch": 1, "roll": 1,
    "heading": 0, "lat": 4, "lon": 4, "gls": 2, "loc": 2, "flap": 0, "n2": 0, "wind_speed": 0,
    "n2_1": 0, "n2_2": 0, "n2_3": 0, "n2_4": 0,
}  # fmt: skip


PROFILE_POINTS = 41


@dataclass
class Result:
    flight_id: str
    flight: dict | None = None
    events: list[dict] | None = None
    payload: bytes | None = None
    error: str | None = None


def replay_payload(f: Flight) -> bytes:
    """One row per second, from a minute before takeoff to a minute after touchdown."""
    first = max(0, f.takeoff // HZ - 60)
    last = min(f.t.size // HZ, f.touchdown // HZ + 60)
    channels = {}
    for name, decimals in CHANNELS.items():
        v = f.x[name][first * HZ : last * HZ].reshape(-1, HZ)
        # The replay must show the value a finding reports, so keep each second's largest load
        # and each engine's lowest speed.
        if name == "g":
            row = v.max(axis=1)
        elif name.startswith("n2_"):
            row = v.min(axis=1)
        else:
            row = v[:, 0]
        if np.isfinite(row).all():
            channels[name] = [round(float(z), decimals) for z in row]
    height = f.landing.height[first * HZ : last * HZ : HZ]
    channels["height"] = [round(float(z)) for z in height]
    body = {"start": first, "channels": channels}
    return gzip.compress(json.dumps(body, separators=(",", ":")).encode(), mtime=0)


def approach_profile(f: Flight) -> list[float]:
    """Height against distance to touchdown, so that approaches can be drawn together."""
    part = slice(f.landing.start, f.touchdown + 1)
    speed = f.gs[part] if np.isfinite(f.gs[part]).all() else f.cas[part]
    travelled = np.cumsum(speed) / HZ / 3600
    to_go = travelled[-1] - travelled
    grid = np.arange(PROFILE_POINTS) * db.PROFILE_STEP_NM
    heights = np.interp(grid, to_go[::-1], f.landing.height[part][::-1])
    return [round(float(h)) for h, d in zip(heights, grid, strict=True) if d <= to_go[0]]


def summarise(f: Flight, events: list[Event], source: str, scored: Scored | None) -> dict:
    def place(i: int) -> str | None:
        a = nearest(float(f.lat[i]), float(f.lon[i]))
        return a.iata if a else None

    td = f.touchdown
    return {
        "id": f.recording.flight_id,
        "source": source,
        "tail": f.recording.tail,
        "recorded_at": f.recording.recorded_at.replace(tzinfo=UTC),
        "takeoff_s": f.takeoff / HZ,
        "touchdown_s": td / HZ,
        "origin": place(f.takeoff),
        "destination": place(td),
        "runway": None,
        "nasa_label": None,
        "max_altitude": float(np.max(f.alt[f.airborne])),
        "touchdown_g": float(np.max(f.g[max(0, td - 2 * HZ) : td + 4 * HZ])),
        "reference_speed": f.landing.reference_speed,
        "stable": not any(e.rule == "unstable_approach" for e in events),
        "go_arounds": len(f.approaches) - 1,
        "profile": approach_profile(f),
        "anomaly_score": scored.score if scored else None,
        "anomaly_reasons": {"top": scored.reasons} if scored else None,
    }


def event_rows(events: list[Event]) -> list[dict]:
    return [
        {
            "rule": e.rule, "severity": e.severity, "start_s": e.start, "end_s": e.end,
            "peak_s": e.peak_at, "value": e.value, "limit": e.limit, "height": e.height,
            "detail": e.detail,
        }
        for e in events
    ]  # fmt: skip


def process(path: Path, source: str, model: Path | None = None) -> Result:
    try:
        f = build_flight(read_recording(path))
        events = detect(f)
        scored = Scorer.load(model).score(f) if model else None
        summary = summarise(f, events, source, scored)
        return Result(path.stem, summary, event_rows(events), replay_payload(f))
    except RecordingError as exc:
        return Result(path.stem, error=str(exc))
    except Exception as exc:  # one odd recording must not stop a run of thousands
        log.exception("unexpected failure in %s", path.name)
        return Result(path.stem, error=f"unexpected failure: {type(exc).__name__}: {exc}")


def store(session: Session, r: Result) -> None:
    """Save a result. Processing a recording again replaces it but keeps analyst reviews."""
    session.execute(delete(db.IngestFailure).where(db.IngestFailure.flight_id == r.flight_id))
    if r.error:
        session.add(db.IngestFailure(flight_id=r.flight_id[:64], reason=r.error[:500]))
        return
    old = session.scalars(select(db.Event).where(db.Event.flight_id == r.flight_id)).all()
    reviews = {(e.rule, round(e.peak_s)): e for e in old if e.review != "open"}
    kept = {
        k: {"review": e.review, "review_note": e.review_note, "reviewed_at": e.reviewed_at}
        for k, e in reviews.items()
    }
    session.execute(delete(db.Flight).where(db.Flight.id == r.flight_id))
    session.expire_all()
    session.add(db.Flight(**r.flight))
    session.flush()
    session.add(db.Series(flight_id=r.flight_id, payload=r.payload))
    for e in r.events:
        review = kept.get((e["rule"], round(e["peak_s"])), {})
        session.add(db.Event(flight_id=r.flight_id, **e, **review))


def run(
    paths: Iterable[Path], source: str, model: Path | None = None, workers: int | None = None
) -> Iterator[Result]:
    """Process and store recordings, yielding each result once it is saved."""
    with (
        ProcessPoolExecutor(workers or os.cpu_count()) as pool,
        Session(db.get_engine()) as session,
    ):
        jobs = [pool.submit(process, p, source, model) for p in paths]
        for job in as_completed(jobs):
            result = job.result()
            store(session, result)
            session.commit()
            yield result


def process_approaches(
    x: np.ndarray, metas: list[Meta], ignore: list[set[str]], model: Path | None
) -> list[Result]:
    """Process a batch of NASA's labelled approaches."""
    scores = Scorer.load(model).score_many(x) if model else [None] * len(metas)
    out = []
    for row, meta, skip, scored in zip(x, metas, ignore, scores, strict=True):
        try:
            f = build_approach(row, meta, skip)
            events = detect(f)
            airports = by_icao()
            origin, destination = airports.get(meta.origin), airports.get(meta.destination)
            summary = summarise(f, events, "nasa", scored) | {
                "origin": origin.iata if origin else meta.origin,
                "destination": destination.iata if destination else meta.destination,
                "runway": meta.runway or None,
                "nasa_label": CLASSES[meta.label],
                "max_altitude": None,
                "touchdown_g": None,
            }
            out.append(Result(meta.flight_id, summary, event_rows(events), replay_payload(f)))
        except RecordingError as exc:
            out.append(Result(meta.flight_id, error=str(exc)))
    return out


# The dashboard's guided demo replays this approach, so even a small share of the set includes it.
DEMO_FLIGHT = "652200204151446"


def run_approaches(
    dataset: Path,
    meta_path: Path,
    model: Path | None = None,
    every: int = 1,
    workers: int | None = None,
    batch: int = 500,
) -> Iterator[int]:
    """Load NASA's labelled approaches, yielding how many are stored so far.

    New flights only: use COPY-sized inserts, because there are about 99,000 of them.
    """
    x, _ = load(dataset)
    metas = read_meta(meta_path)
    if len(metas) != len(x):
        raise ValueError(f"{len(metas)} rows of metadata for {len(x)} approaches")
    bad = unreliable_guidance(x, metas)
    log.info("ignoring landing guidance on %d runways", len(bad))
    ignore = [bad.get((m.destination, m.runway), set()) for m in metas]
    done = 0
    with (
        ProcessPoolExecutor(workers or os.cpu_count()) as pool,
        Session(db.get_engine()) as session,
    ):
        have = set(session.scalars(select(db.Flight.id)))
        todo = [
            i
            for i, m in enumerate(metas)
            if (i % every == 0 or m.flight_id == DEMO_FLIGHT) and m.flight_id not in have
        ]
        groups = [todo[i : i + batch] for i in range(0, len(todo), batch)]
        # Keep a few batches in flight, so the whole set is never copied to the workers at once.
        ahead = 2 * (workers or os.cpu_count() or 1)
        for i in range(0, len(groups), ahead):
            jobs = [
                pool.submit(
                    process_approaches,
                    x[g],
                    [metas[k] for k in g],
                    [ignore[k] for k in g],
                    model,
                )
                for g in groups[i : i + ahead]
            ]
            for job in as_completed(jobs):
                results = job.result()
                good = [r for r in results if r.flight]
                session.execute(insert(db.Flight), [r.flight for r in good])
                session.execute(
                    insert(db.Series),
                    [{"flight_id": r.flight_id, "payload": r.payload} for r in good],
                )
                events = [e | {"flight_id": r.flight_id} for r in good for e in r.events]
                if events:
                    session.execute(insert(db.Event), events)
                for r in results:
                    if r.error:
                        session.merge(db.IngestFailure(flight_id=r.flight_id, reason=r.error))
                session.commit()
                done += len(good)
                yield done
