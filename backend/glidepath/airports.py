"""Nearest airport lookup. Data: OurAirports (public domain), North America only."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files

import numpy as np


@dataclass(frozen=True)
class Airport:
    icao: str
    iata: str
    name: str
    city: str
    lat: float
    lon: float
    elevation: float | None  # ft


@lru_cache
def airports() -> tuple[Airport, ...]:
    with files(__package__).joinpath("data/airports.csv").open() as fh:
        return tuple(
            Airport(
                r["icao"],
                r["iata"],
                r["name"],
                r["city"],
                float(r["lat"]),
                float(r["lon"]),
                float(r["elevation_ft"]) if r["elevation_ft"] else None,
            )  # fmt: skip
            for r in csv.DictReader(fh)
        )


@lru_cache
def by_icao() -> dict[str, Airport]:
    return {a.icao: a for a in airports()}


def nearest(lat: float, lon: float, within_nm: float = 5) -> Airport | None:
    if not (np.isfinite(lat) and np.isfinite(lon)):
        return None
    table = airports()
    lats, lons = np.array([(a.lat, a.lon) for a in table]).T
    # Flat-earth distance is accurate to well under a mile at this range.
    d = 60 * np.hypot(lats - lat, (lons - lon) * np.cos(np.radians(lat)))
    i = int(np.argmin(d))
    return table[i] if d[i] <= within_nm else None
