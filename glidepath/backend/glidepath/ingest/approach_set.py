"""Treat NASA's labelled approaches as short flights, so the same rules and replay apply.

The set holds 99,837 real approaches from 35 aircraft: the last 160 seconds before touchdown,
once per second. It has no radio altitude, ground speed, vertical speed or landing load rate, so
rules that need those stay silent.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..airports import by_icao
from ..anomaly.data import COLUMNS
from .flight import (
    CONTINUOUS,
    DISCRETE,
    GLIDESLOPE_DDM_PER_DOT,
    HZ,
    LOCALIZER_DDM_PER_DOT,
    Approach,
    Flight,
    flap_percent,
    smooth,
)
from .recording import Recording, RecordingError, Signal, parse_name

# Pressure altitude reads about this much low beside the runway, in ground effect.
GROUND_ERROR = 28.0
# Without a radio altimeter, height is uncertain by some tens of feet.
FLOOR = 100.0


@dataclass(frozen=True)
class Meta:
    flight_id: str
    origin: str
    destination: str
    runway: str
    label: int


def read_meta(path: Path) -> list[Meta]:
    with path.open() as fh:
        return [
            Meta(
                r["flight_record"], r["departure_airport"], r["arrival_airport"],
                "" if r["arrival_runway"] == "NAN" else r["arrival_runway"], int(r["label"]),
            )
            for r in csv.DictReader(fh)
        ]  # fmt: skip


def runway_elevation(altitude: np.ndarray, airport: str) -> float:
    at_end = float(np.median(altitude[-3:])) + GROUND_ERROR
    found = by_icao().get(airport)
    published = found.elevation if found else None
    # A wrong altimeter setting shows up as a large gap. Trust the landing itself then.
    return published if published is not None and abs(published - at_end) < 150 else at_end


def unreliable_guidance(x: np.ndarray, metas: list[Meta]) -> dict[tuple[str, str], set[str]]:
    """Runways where a glideslope or localizer reading does not describe the approach.

    Some runways have no glideslope, yet the receiver still reports a drifting value. One flight
    cannot reveal that, but many can: if a fifth of all landings on a runway are more than one dot
    off between about 500 and 200 ft, the signal is the likelier fault.
    """
    groups = defaultdict(list)
    for i, m in enumerate(metas):
        groups[m.destination, m.runway].append(i)
    columns = {"gls": ("GLS", GLIDESLOPE_DDM_PER_DOT), "loc": ("LOC", LOCALIZER_DDM_PER_DOT)}
    index = {name: i for i, (_, name) in enumerate(COLUMNS)}
    bad: dict[tuple[str, str], set[str]] = {}
    for runway, rows in groups.items():
        if len(rows) < 30:
            continue
        for signal, (name, per_dot) in columns.items():
            low = np.median(np.abs(x[rows, 105:135, index[name]]), axis=1) / per_dot
            if (low > 1).mean() > 0.2:
                bad.setdefault(runway, set()).add(signal)
    return bad


def build_approach(x: np.ndarray, meta: Meta, ignore: Collection[str] = ()) -> Flight:
    """One (160, 20) window as a Flight that starts in the air and ends at touchdown."""
    if not np.isfinite(x).all():
        raise RecordingError("the approach has missing values")
    tail, recorded_at = parse_name(Path(meta.flight_id))
    signals = {name: Signal(x[:, i].astype(float), 1.0) for i, (_, name) in enumerate(COLUMNS)}
    signals["ALT"] = signals["BAL1"]
    rec = Recording(meta.flight_id, tail, recorded_at, signals)
    t = np.arange((x.shape[0] - 1) * HZ + 1) / HZ
    v = {k: rec.resample(n, t, discrete=n in ("TH", "WD")) for k, n in CONTINUOUS.items()}
    v |= {k: rec.resample(n, t, discrete=True) for k, n in DISCRETE.items()}
    for i in range(1, 5):  # only the average of the engines was published
        v[f"n2_{i}"] = np.full(t.size, np.nan)
    v["n2"] = rec.resample("N2", t)
    v["flap"] = flap_percent(v["flap"])
    v["gls"] = v["gls"] / GLIDESLOPE_DDM_PER_DOT
    v["loc"] = v["loc"] / LOCALIZER_DDM_PER_DOT
    for signal in ignore:
        v[signal] = np.full(t.size, np.nan)
    v["vs"] = np.gradient(smooth(v["alt"], 8), 1 / HZ) * 60
    height = v["alt"] - runway_elevation(x[:, 3], meta.destination)
    v["ralt"] = np.maximum(height, 0)

    end = t.size - 1
    final = (height < 200) & (height > 50)
    speeds = v["cas"][final]
    reference = float(np.median(speeds)) if speeds.size else float(v["cas"][end])
    approach = Approach(0, end, True, height, reference, floor=FLOOR)
    return Flight(rec, t, v, 0, end, [approach])
