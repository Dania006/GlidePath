"""Turn a raw recording into a flight: one clock, known units, and named moments."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .recording import Recording, RecordingError

HZ = 8  # the vertical acceleration rate, which hard landing detection depends on

CONTINUOUS = {
    "alt": "ALT", "ralt": "RALT", "cas": "CAS", "cas_max": "CASM", "gs": "GS", "vs": "IVV",
    "g": "VRTG", "g_lat": "LATG", "pitch": "PTCH", "roll": "ROLL", "heading": "TH",
    "lat": "LATP", "lon": "LONP", "gls": "GLS", "loc": "LOC", "flap": "FLAP", "aoa": "AOAC",
    "wind_speed": "WS", "wind_dir": "WD",
    **{f"n1_{i}": f"N1_{i}" for i in range(1, 5)},
    **{f"n2_{i}": f"N2_{i}" for i in range(1, 5)},
    **{f"egt_{i}": f"EGT_{i}" for i in range(1, 5)},
}  # fmt: skip
DISCRETE = {"gear": "LGDN", "wow": "WOW", "shaker": "SHKR", "windshear": "WSHR", "gpws": "GPWS"}
REQUIRED = ("alt", "ralt", "cas", "vs", "g", "pitch", "roll")
# Angles jump from 359 to 0 and must not be averaged across the jump.
ANGLES = ("heading", "wind_dir")

# ILS deviation in DDM, the difference in depth of modulation, for one dot on the display.
GLIDESLOPE_DDM_PER_DOT = 0.0875
LOCALIZER_DDM_PER_DOT = 0.0775


@dataclass
class Approach:
    """A descent towards a runway that ended in a landing or a go-around."""

    start: int
    end: int
    landed: bool
    # Height above the runway, from pressure altitude high up and radio altitude low down.
    height: np.ndarray
    reference_speed: float
    # Heights below this are too uncertain to judge. Zero when a radio altimeter was recorded.
    floor: float = 0.0

    def first_below(self, feet: float) -> int | None:
        """Index where the aircraft last came down through `feet`."""
        above = np.flatnonzero(self.height[self.start : self.end + 1] > feet)
        if above.size == 0:
            return None
        return min(self.start + int(above[-1]) + 1, self.end)

    def band(self, top: float, bottom: float) -> slice | None:
        a, b = self.first_below(top), self.first_below(max(bottom, self.floor))
        return slice(a, b) if a is not None and b is not None and b > a else None


@dataclass
class Flight:
    recording: Recording
    t: np.ndarray
    x: dict[str, np.ndarray]
    takeoff: int
    touchdown: int
    approaches: list[Approach] = field(default_factory=list)

    def __getattr__(self, name: str) -> np.ndarray:
        try:
            return self.__dict__["x"][name]
        except KeyError:
            raise AttributeError(name) from None

    @property
    def airborne(self) -> np.ndarray:
        mask = np.zeros(self.t.size, bool)
        mask[self.takeoff : self.touchdown] = True
        return mask

    @property
    def landing(self) -> Approach:
        return self.approaches[-1]

    def has(self, name: str) -> bool:
        v = self.x[name]
        return bool(np.isfinite(v).any() and np.nanmax(v) != np.nanmin(v))


def smooth(v: np.ndarray, seconds: float) -> np.ndarray:
    """Centred moving average that does not pull the ends towards zero."""
    n = max(1, int(seconds * HZ)) | 1
    if n == 1 or v.size < n:
        return v
    return np.convolve(np.pad(v, n // 2, mode="edge"), np.ones(n) / n, mode="valid")


def flap_percent(raw: np.ndarray) -> np.ndarray:
    """Flap position as a share of the furthest setting used. Raw units differ by source."""
    top = np.nanmax(raw) if np.isfinite(raw).any() else 0.0
    return 100 * raw / top if top > 0 else np.full(raw.shape, np.nan)


def spans(mask: np.ndarray) -> list[tuple[int, int]]:
    """Half-open index ranges where `mask` is true."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(np.int8), [0]))))
    return [(int(a), int(b)) for a, b in zip(edges[::2], edges[1::2], strict=True)]


def _find_flight(ralt: np.ndarray, cas: np.ndarray) -> tuple[int, int]:
    """Longest airborne stretch, as indices."""
    # Radio altitude can drop out at height, so altitude alone cannot end a flight.
    airborne = (ralt > 20) & (cas > 60)
    joined = airborne.copy()
    for a, b in spans(~airborne):
        inside = a > 0 and b < airborne.size and (b - a) < 60 * HZ
        if inside and cas[a:b].min() > 60:
            joined[a:b] = True
    stretches = [s for s in spans(joined) if s[1] - s[0] > 180 * HZ]
    if not stretches:
        raise RecordingError("no flight in this recording, only ground time")
    return max(stretches, key=lambda s: s[1] - s[0])


def _touchdown(x: dict[str, np.ndarray], down20: int) -> int:
    """Refine the touchdown from the moment the aircraft passed 20 ft."""
    window = slice(down20, min(down20 + 40 * HZ, x["ralt"].size))
    ralt, wow = x["ralt"][window], x["wow"]
    if ralt.size == 0:
        raise RecordingError("the recording ends before touchdown")
    # The switch reads 1 in the air on this fleet. Compare with cruise instead of assuming it.
    in_air = np.nanmedian(wow[max(0, down20 - 60 * HZ) : down20])
    on_ground = np.flatnonzero(wow[window] != in_air)
    if np.isfinite(in_air) and on_ground.size:
        # The switch is sampled once a second. The first contact shows up in the acceleration.
        guess = down20 + int(on_ground[0])
        a, b = max(down20, guess - 2 * HZ), min(guess + HZ, x["g"].size)
        return a + int(np.argmax(x["g"][a:b]))
    floor = np.percentile(ralt, 5)
    return down20 + int(np.argmax(ralt <= floor + 2))


def _approaches(x: dict[str, np.ndarray], takeoff: int, touchdown: int) -> list[Approach]:
    alt, ralt = x["alt"], x["ralt"]

    def build(end: int, begin: int, landed: bool) -> Approach:
        field_elevation = alt[end] - max(ralt[end], 0)
        pressure = alt - field_elevation
        w = np.clip((pressure - 300) / 400, 0, 1)  # blend between 300 and 700 ft
        height = w * pressure + (1 - w) * ralt
        high = np.flatnonzero(height[begin:end] > 3000)
        start = begin + (int(high[-1]) if high.size else 0)
        final = (height[start:end] < 200) & (height[start:end] > 50)
        speeds = x["cas"][start:end][final]
        ref = float(np.median(speeds)) if speeds.size else float(x["cas"][end])
        return Approach(start, end, landed, height, ref)

    # A go-around comes below 1,000 ft, climbs through 1,500 ft and stays in the air.
    found, begin = [], takeoff
    low = [s for s in spans(ralt[takeoff:touchdown] < 1500) if s[1] - s[0] > 5 * HZ]
    for a, b in low:
        a, b = a + takeoff, b + takeoff
        lowest = a + int(np.argmin(ralt[a:b]))
        climbed = b < touchdown and alt[b] > alt[lowest] + 500
        if a > takeoff + 60 * HZ and ralt[lowest] < 1000 and climbed:
            # Terrain can also bring the ground closer. A real go-around has a level or
            # climbing pressure altitude after, and a descent before, the lowest point.
            before = max(takeoff, lowest - 60 * HZ)
            if alt[before] > alt[lowest] + 300:
                found.append(build(lowest, begin, landed=False))
                begin = lowest
    found.append(build(touchdown, begin, landed=True))
    return found


def build_flight(rec: Recording) -> Flight:
    t = rec.clock(HZ)
    x = {k: rec.resample(v, t, discrete=k in ANGLES) for k, v in CONTINUOUS.items()}
    x |= {k: rec.resample(v, t, discrete=True) for k, v in DISCRETE.items()}
    missing = [CONTINUOUS[k] for k in REQUIRED if not np.isfinite(x[k]).any()]
    if missing:
        raise RecordingError(f"required parameters are missing: {', '.join(missing)}")
    x["vs"] = smooth(x["vs"], 3)
    x["n2"] = np.mean([x[f"n2_{i}"] for i in range(1, 5)], axis=0)
    x["flap"] = flap_percent(x["flap"])
    x["gls"] = x["gls"] / GLIDESLOPE_DDM_PER_DOT
    x["loc"] = x["loc"] / LOCALIZER_DDM_PER_DOT

    takeoff, down20 = _find_flight(x["ralt"], x["cas"])
    if down20 >= t.size - HZ:
        raise RecordingError("the recording ends before touchdown")
    touchdown = _touchdown(x, down20)
    return Flight(rec, t, x, takeoff, touchdown, _approaches(x, takeoff, touchdown))
