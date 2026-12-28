"""Rules that find safety events in a flight.

Every rule takes a Flight and its limits and yields Events. A rule yields nothing when the
parameters it needs were not recorded, so missing data never looks like a problem.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from importlib.resources import files

import numpy as np
import yaml

from ..ingest.flight import HZ, Approach, Flight, spans

SEVERITIES = ("low", "medium", "high")


@dataclass(frozen=True)
class Limits:
    key: str
    title: str
    why: str
    unit: str
    basis: str
    limits: tuple[float, ...] = ()
    seconds: float = 0.0
    descending: bool = False  # smaller values are worse

    def severity(self, value: float) -> str | None:
        hits = [value <= x if self.descending else value >= x for x in self.limits]
        return SEVERITIES[sum(hits) - 1] if any(hits) else None


@dataclass(frozen=True)
class Event:
    rule: str
    severity: str
    start: float
    end: float
    peak_at: float
    value: float
    limit: float | None
    height: float | None = None
    detail: str = ""


def load_limits(text: str | None = None) -> dict[str, Limits]:
    raw = yaml.safe_load(text or files(__package__).joinpath("limits.yaml").read_text())
    out = {}
    for key, v in raw.items():
        values = tuple(float(x) for x in v.pop("limits", ()))
        out[key] = Limits(key=key, limits=values, **v)
    return out


Rule = Callable[[Flight, Limits], Iterator[Event]]
RULES: dict[str, Rule] = {}


def rule(key: str) -> Callable[[Rule], Rule]:
    def register(fn: Rule) -> Rule:
        RULES[key] = fn
        return fn

    return register


def exceedances(
    f: Flight, lim: Limits, values: np.ndarray, where: np.ndarray, height: np.ndarray | None = None
) -> Iterator[Event]:
    """Yield one event for each stretch where `values` stays beyond the first limit."""
    first = lim.limits[0]
    safe = np.where(np.isfinite(values), values, np.inf if lim.descending else -np.inf)
    beyond = (safe <= first) if lim.descending else (safe >= first)
    for a, b in spans(beyond & where):
        if (b - a) / HZ < lim.seconds:
            continue
        peak = a + int(np.argmin(safe[a:b]) if lim.descending else np.argmax(safe[a:b]))
        yield Event(
            rule=lim.key,
            severity=lim.severity(float(safe[peak])) or SEVERITIES[0],
            start=a / HZ,
            end=b / HZ,
            peak_at=peak / HZ,
            value=float(safe[peak]),
            limit=first,
            height=float(height[peak]) if height is not None else None,
        )


def _mask(f: Flight, part: slice | None) -> np.ndarray:
    m = np.zeros(f.t.size, bool)
    if part is not None:
        m[part] = True
    return m


def following(f: Flight, ap: Approach, signal: str) -> bool:
    """True when the aircraft was following the ILS, so that its deviation means something."""
    # Judge the lower part: NASA's high approaches start far above the beam and then join it.
    part = ap.band(600, 200)
    # A receiver with no signal repeats one value.
    if part is None or not f.has(signal) or np.ptp(f.x[signal][part]) == 0:
        return False
    # On the centreline but far off the glideslope is a high approach. Far off the centreline
    # means the receiver was tuned to something else, or the approach was flown by eye.
    if not f.has("loc") or np.median(np.abs(f.loc[part])) >= 0.5:
        return False
    return signal == "loc" or bool(np.median(np.abs(f.gls[part])) < 2.5)


def _each_approach(f: Flight, top: float, bottom: float) -> Iterator[tuple[Approach, np.ndarray]]:
    for ap in f.approaches:
        yield ap, _mask(f, ap.band(top, bottom))


@rule("approach_fast")
def approach_fast(f: Flight, lim: Limits) -> Iterator[Event]:
    for ap, m in _each_approach(f, 1000, 50):
        yield from exceedances(f, lim, f.cas - ap.reference_speed, m, ap.height)


@rule("approach_slow")
def approach_slow(f: Flight, lim: Limits) -> Iterator[Event]:
    for ap, m in _each_approach(f, 1000, 50):
        yield from exceedances(f, lim, ap.reference_speed - f.cas, m, ap.height)


@rule("approach_sink_rate")
def approach_sink_rate(f: Flight, lim: Limits) -> Iterator[Event]:
    for ap, m in _each_approach(f, 1000, 50):
        yield from exceedances(f, lim, -f.vs, m, ap.height)


@rule("approach_glideslope")
def approach_glideslope(f: Flight, lim: Limits) -> Iterator[Event]:
    # Below 200 ft the glideslope beam is too narrow to use.
    for ap, m in _each_approach(f, 1000, 200):
        if following(f, ap, "gls"):
            for e in exceedances(f, lim, np.abs(f.gls), m, ap.height):
                above = f.gls[int(e.peak_at * HZ)] > 0
                yield replace(e, detail="above" if above else "below")


@rule("approach_localizer")
def approach_localizer(f: Flight, lim: Limits) -> Iterator[Event]:
    for ap, m in _each_approach(f, 1000, 200):
        if following(f, ap, "loc"):
            yield from exceedances(f, lim, np.abs(f.loc), m, ap.height)


@rule("approach_bank")
def approach_bank(f: Flight, lim: Limits) -> Iterator[Event]:
    for ap, m in _each_approach(f, 500, 50):
        yield from exceedances(f, lim, np.abs(f.roll), m, ap.height)


def flaps_set_at(f: Flight, ap: Approach) -> tuple[int, float] | None:
    """When the flaps reached their landing position, and the height at that moment."""
    if not f.has("flap"):
        return None
    flap = f.flap[ap.start : ap.end]
    if flap.size == 0 or np.nanmax(flap) <= 0:
        return None
    travel = np.nanmax(f.flap) - np.nanmin(f.flap)
    if travel < 0.05 * np.nanmax(f.flap):
        return None  # already set when the data begins
    moving = np.flatnonzero(np.abs(flap - flap[-1]) > 0.05 * travel)
    if moving.size == 0:
        return None
    i = min(ap.start + int(moving[-1]) + 1, ap.end)
    return i, float(ap.height[i])


@rule("late_flaps")
def late_flaps(f: Flight, lim: Limits) -> Iterator[Event]:
    for ap in f.approaches:
        if not ap.landed:
            continue  # the flaps are retracted again in a go-around
        found = flaps_set_at(f, ap)
        if found and (sev := lim.severity(found[1])):
            i, height = found
            at = i / HZ
            yield Event(lim.key, sev, at, at, at, height, lim.limits[0], height)


STABILITY = {
    "speed": ("approach_fast", "approach_slow"),
    "sink rate": ("approach_sink_rate",),
    "glideslope": ("approach_glideslope",),
    "centreline": ("approach_localizer",),
    "bank": ("approach_bank",),
    "flaps": ("late_flaps",),
}


def unstable_approach(found: Iterable[Event], f: Flight, lim: Limits) -> Iterator[Event]:
    """Combine the approach checks: anything still out of limits below 500 ft."""
    ap = f.landing
    gate = ap.first_below(500)
    if gate is None:
        return
    low = [e for e in found if e.end >= gate / HZ and e.start <= ap.end / HZ]
    failed = [
        name
        for name, rules in STABILITY.items()
        # Flaps are an instant, so the height decides. The rest last for a while.
        if any(e.rule in rules and (e.rule != "late_flaps" or (e.height or 0) < 500) for e in low)
    ]
    if failed:
        start = gate / HZ
        n = float(len(failed))
        yield Event(
            lim.key, lim.severity(n) or "low", start, ap.end / HZ, start, n, lim.limits[0],
            500.0, ", ".join(failed),
        )  # fmt: skip


@rule("go_around")
def go_around(f: Flight, lim: Limits) -> Iterator[Event]:
    for ap in f.approaches:
        if not ap.landed:
            at, height = ap.end / HZ, float(f.ralt[ap.end])
            yield Event(lim.key, "medium", at, min(at + 60, f.t[-1]), at, height, None, height)


@rule("hard_landing")
def hard_landing(f: Flight, lim: Limits) -> Iterator[Event]:
    a, b = max(0, f.touchdown - 2 * HZ), min(f.t.size, f.touchdown + 4 * HZ)
    i = a + int(np.argmax(f.g[a:b]))
    if sev := lim.severity(float(f.g[i])):
        yield Event(lim.key, sev, a / HZ, b / HZ, i / HZ, float(f.g[i]), lim.limits[0], 0.0)


@rule("long_flare")
def long_flare(f: Flight, lim: Limits) -> Iterator[Event]:
    at50 = f.landing.first_below(50)
    if at50 is None or f.landing.floor > 50:
        return
    took = (f.touchdown - at50) / HZ
    if sev := lim.severity(took):
        end = f.touchdown / HZ
        yield Event(lim.key, sev, at50 / HZ, end, end, took, lim.limits[0], 0.0)


@rule("high_pitch_landing")
def high_pitch_landing(f: Flight, lim: Limits) -> Iterator[Event]:
    if f.landing.floor > 0:
        return
    a, b = max(0, f.touchdown - HZ), min(f.t.size, f.touchdown + 2 * HZ)
    i = a + int(np.argmax(f.pitch[a:b]))
    if sev := lim.severity(float(f.pitch[i])):
        yield Event(lim.key, sev, a / HZ, b / HZ, i / HZ, float(f.pitch[i]), lim.limits[0], 0.0)


@rule("excessive_bank")
def excessive_bank(f: Flight, lim: Limits) -> Iterator[Event]:
    yield from exceedances(f, lim, np.abs(f.roll), f.airborne, f.landing.height)


@rule("descent_rate_low")
def descent_rate_low(f: Flight, lim: Limits) -> Iterator[Event]:
    where = f.airborne & (f.ralt < 2500) & (f.ralt > 50)
    yield from exceedances(f, lim, -f.vs, where, f.ralt)


@rule("speed_below_10000")
def speed_below_10000(f: Flight, lim: Limits) -> Iterator[Event]:
    yield from exceedances(f, lim, f.cas, f.airborne & (f.alt < 9800), f.landing.height)


@rule("overspeed")
def overspeed(f: Flight, lim: Limits) -> Iterator[Event]:
    if f.has("cas_max") and np.nanmedian(f.cas_max[f.airborne]) > 200:
        yield from exceedances(f, lim, f.cas - f.cas_max, f.airborne, f.landing.height)


@rule("engine_shutdown")
def engine_shutdown(f: Flight, lim: Limits) -> Iterator[Event]:
    for i in range(1, 5):
        core = f.x[f"n2_{i}"]
        # Only trust a sensor that showed the engine running in this flight.
        if np.isfinite(core).any() and np.nanpercentile(core[f.airborne], 90) > 60:
            for e in exceedances(f, lim, core, f.airborne, f.landing.height):
                yield replace(e, severity="high", detail=f"engine {i}")


def _warning(f: Flight, lim: Limits, name: str) -> Iterator[Event]:
    if not f.has(name):
        return
    v = f.x[name]
    quiet = np.median(v[f.airborne])  # some switches read 1 when nothing is wrong
    for a, b in spans((v != quiet) & f.airborne):
        took = (b - a) / HZ
        if took >= lim.limits[0]:
            at = a / HZ
            height = float(f.landing.height[a])
            yield Event(lim.key, "high", at, b / HZ, at, took, lim.limits[0], height)


@rule("stick_shaker")
def stick_shaker(f: Flight, lim: Limits) -> Iterator[Event]:
    yield from _warning(f, lim, "shaker")


@rule("windshear_warning")
def windshear_warning(f: Flight, lim: Limits) -> Iterator[Event]:
    yield from _warning(f, lim, "windshear")


def detect(f: Flight, limits: dict[str, Limits] | None = None) -> list[Event]:
    limits = limits or load_limits()
    found = [e for key, fn in RULES.items() if key in limits for e in fn(f, limits[key])]
    if "unstable_approach" in limits:
        found += unstable_approach(found, f, limits["unstable_approach"])
    return sorted(found, key=lambda e: e.start)
