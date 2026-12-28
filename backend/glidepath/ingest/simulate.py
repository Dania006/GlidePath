"""Write simulated flights in the NASA file format.

Tests need flights with a known fault at a known moment, which real recordings cannot give.
Simulated flights are always stored with source `simulated` and labelled in the dashboard.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.io import savemat

from .flight import GLIDESLOPE_DDM_PER_DOT, LOCALIZER_DDM_PER_DOT

FIELD = 800.0  # pressure altitude of both runways, ft
DT = 1 / 16


@dataclass(frozen=True)
class Plan:
    """What goes wrong. The defaults describe a flight with nothing to report."""

    touchdown_g: float = 1.25
    speed_excess: float = 0.0  # kt over reference from 1,000 ft to 350 ft
    glideslope_dots: float = 0.0  # from 900 ft to 300 ft
    bank: float = 0.0  # at 300 ft
    sink_extra: float = 0.0  # ft/min from 800 ft to 300 ft
    flaps_at: float = 1500.0  # height where landing flaps are set
    flare_seconds: float = 6.0
    go_around: bool = False
    engine_out: int = 0
    seed: int = 0


def _profile(plan: Plan) -> dict[str, np.ndarray]:
    """Fly the flight step by step so that height and vertical speed agree."""
    h, v = 0.0, 0.0
    rows, phase, timer, gone_around, touched = [], "roll", 0.0, not plan.go_around, None
    while True:
        vs = 0.0
        if phase == "roll":
            v += 3.2 * DT
            if v > 130:
                phase = "climb"
        elif phase == "climb":
            vs = 2200 if h < 15000 else 1500
            v += np.clip((240 if h < 9500 else 280) - v, -1, 1) * DT
            if h > 20000:
                phase, timer = "cruise", 0.0
        elif phase == "cruise":
            timer += DT
            if timer > 240:
                phase = "descent"
        elif phase == "descent":
            vs = -1800 if h > 3000 else -650
            v += np.clip((240 if h > 4000 else 150) - v, -1.2, 1.2) * DT
            if h < 2200:
                phase = "final"
        elif phase == "final":
            extra = plan.sink_extra if 300 < h < 800 else 0
            vs = -650 - extra
            target = 125 + (plan.speed_excess if 350 < h < 1100 else 0) + (15 if h > 1500 else 0)
            v += np.clip(target - v, -1.5, 1.5) * DT
            if not gone_around and h < 400:
                phase, gone_around = "missed", True
            elif h < 50:
                phase, timer = "flare", 0.0
        elif phase == "missed":
            vs = 1800
            v += np.clip(160 - v, -1, 1) * DT
            if h > 3500:
                phase = "descent"
        elif phase == "flare":
            timer += DT
            vs = -max(50 / plan.flare_seconds * 60, 1) if h > 0.4 else 0
            if h <= 0.4:
                phase, touched, timer = "rollout", len(rows), 0.0
        elif phase == "rollout":
            timer += DT
            h = 0.0
            v = max(v - 4 * DT, 15)
            if timer > 60:
                break
        h = max(h + vs / 60 * DT, 0.0)
        rows.append((h, v, vs, ("roll", "climb", "cruise", "descent", "final", "missed", "flare",
                                "rollout").index(phase)))  # fmt: skip
    h, v, vs, ph = np.array(rows).T
    return {"h": h, "v": v, "vs": vs, "phase": ph, "touched": np.array([touched])}


def simulate(path: Path, plan: Plan | None = None) -> Path:
    """Write one flight to `path`, which must be named like `687200403251602.mat`."""
    plan = plan or Plan()
    rng = np.random.default_rng(plan.seed)
    p = _profile(plan)
    h, v, vs, ph = p["h"], p["v"], p["vs"], p["phase"]
    n, touched = h.size, int(p["touched"][0])
    last = np.zeros(n, bool)
    last[np.flatnonzero(ph != 4).max(initial=0) :] = True
    descents = np.flatnonzero(ph == 3)
    final = np.arange(n) > descents[-1]

    def noise(size: float) -> np.ndarray:
        return rng.normal(0, size, n)

    g = 1 + noise(0.015)
    g[touched - 1 : touched + 4] = plan.touchdown_g
    gls = noise(0.05) + np.where(final & (h < 900) & (h > 300), plan.glideslope_dots, 0)
    roll = noise(0.3) + np.where(final & (h < 400) & (h > 250), plan.bank, 0)
    roll += np.where((ph == 1) & (h > 5000) & (h < 7000), 20, 0)
    flap = np.where((ph == 0) | (ph == 1) & (h < 1500), 18.0, 0.0)
    flap = np.where(np.isin(ph, (3, 4, 6)) & (h < 3000), 18.0, flap)
    flap = np.where((final & (h < plan.flaps_at)) | (ph == 7), 33.0, flap)
    on_ground = (np.arange(n) >= touched) | (np.arange(n) < np.argmax(h > 1))

    heading = np.interp(np.arange(n), [0, n * 0.3, n * 0.35, n], [90, 90, 60, 60])
    dist = np.cumsum(v * 1.2) * DT / 3600  # nautical miles
    step = np.diff(dist, prepend=0)
    lat = 44.88 + np.cumsum(step * np.cos(np.radians(heading))) / 60
    lon = -93.22 + np.cumsum(step * np.sin(np.radians(heading))) / 60 / np.cos(np.radians(45))
    core = np.where(np.isin(ph, (1, 5)), 95.0, 85.0) + noise(0.1)

    out: dict[str, tuple[np.ndarray, float, str]] = {
        "ALT": (h + FIELD, 4, "FEET"),
        "RALT": (np.minimum(h, 4000) + noise(0.2), 8, "FEET"),
        "CAS": (v + noise(0.3), 4, "KNOTS"),
        "CASM": (np.full(n, 300.0), 4, "KNOTS"),
        "GS": (v * (1 + h / 60000), 4, "KNOTS"),
        "IVV": (vs + noise(20), 16, "FT/MIN"),
        "VRTG": (g, 8, "G"),
        "LATG": (noise(0.01), 4, "G"),
        "PTCH": (np.where(vs > 0, 8, 2) + noise(0.1), 8, "DEG"),
        "ROLL": (roll, 8, "DEG"),
        "TH": (heading, 4, "DEG"),
        "LATP": (lat, 1, "DEG"),
        "LONP": (lon, 1, "DEG"),
        "GLS": (gls * GLIDESLOPE_DDM_PER_DOT, 1, "DDM"),
        "LOC": (noise(0.03) * LOCALIZER_DDM_PER_DOT, 1, "DDM"),
        "FLAP": (flap, 1, "DEG"),
        "AOAC": (4 + noise(0.1), 4, "DEG"),
        "WS": (np.full(n, 12.0), 4, "KNOTS"),
        "WD": (np.full(n, 270.0), 4, "DEG"),
        "LGDN": ((~(final | on_ground)).astype(float), 1, "UNITS"),
        "WOW": ((~on_ground).astype(float), 1, "UNITS"),
        "SHKR": (np.zeros(n), 2, "UNITS"),
        "WSHR": (np.zeros(n), 1, "UNITS"),
    }
    for i in range(1, 5):
        dead = (ph == 2) | (np.arange(n) > np.argmax(ph == 2))
        stopped = dead & (plan.engine_out == i)
        out[f"N1_{i}"] = (np.where(stopped, 5, core - 15), 4, "%RPM")
        out[f"N2_{i}"] = (np.where(stopped, 10, core), 4, "%RPM")
        out[f"EGT_{i}"] = (np.where(stopped, 80, 480) + noise(2), 4, "DEG")

    savemat(
        path,
        {
            name: {
                "data": data[:: round(1 / (rate * DT))], "Rate": float(rate), "Units": units,
                "Description": name, "Alpha": name,
            }
            for name, (data, rate, units) in out.items()
        },
        do_compression=True,
    )  # fmt: skip
    return path
