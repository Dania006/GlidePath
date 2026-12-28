"""Read NASA DASHlink flight recordings.

Each .mat file is one recording with about 186 parameters. Every parameter is a struct with
`data`, `Rate` (samples per second), `Units`, `Description` and `Alpha`, and rates run from
0.25 Hz to 16 Hz, so parameters have to be put on one clock before they can be compared.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy.io import loadmat

FILENAME = re.compile(r"^(?P<tail>\d{3})(?P<stamp>\d{12})$")


class RecordingError(ValueError):
    """The file is not a recording that can be analysed."""


@dataclass(frozen=True)
class Signal:
    data: np.ndarray
    rate: float
    units: str = ""
    description: str = ""


@dataclass
class Recording:
    flight_id: str
    tail: str
    recorded_at: datetime
    signals: dict[str, Signal] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return max((s.data.size / s.rate for s in self.signals.values()), default=0.0)

    def clock(self, hz: float) -> np.ndarray:
        return np.arange(int(self.duration * hz)) / hz

    def resample(self, name: str, t: np.ndarray, *, discrete: bool = False) -> np.ndarray:
        """Return a parameter on clock `t`, or NaNs when it was not recorded.

        Switches and modes hold their last value. Interpolating them would invent states
        that never existed, such as a landing gear lever at 0.5.
        """
        sig = self.signals.get(name)
        if sig is None or sig.data.size == 0:
            return np.full(t.shape, np.nan)
        if discrete:
            # The epsilon keeps 0.1 * 10 style rounding from picking the previous sample.
            idx = np.floor(t * sig.rate + 1e-9).astype(int)
            return sig.data[np.clip(idx, 0, sig.data.size - 1)]
        return np.interp(t, np.arange(sig.data.size) / sig.rate, sig.data)


def parse_name(path: Path) -> tuple[str, datetime]:
    """`687200403251602.mat` is tail 687 on 2004-03-25 at 16:02."""
    m = FILENAME.match(path.stem)
    if not m:
        raise RecordingError(f"{path.name}: expected a tail number and a timestamp in the name")
    try:
        return m["tail"], datetime.strptime(m["stamp"], "%Y%m%d%H%M")
    except ValueError as exc:
        raise RecordingError(f"{path.name}: the timestamp in the name is not a date") from exc


def read_recording(path: str | Path) -> Recording:
    path = Path(path)
    tail, recorded_at = parse_name(path)
    try:
        raw = loadmat(path, squeeze_me=True, struct_as_record=False)
    except Exception as exc:  # scipy raises many types for damaged files
        raise RecordingError(f"{path.name}: not a readable MATLAB file ({exc})") from exc

    signals = {}
    for name, value in raw.items():
        if name.startswith(("__", "VAR_")) or not hasattr(value, "data"):
            continue
        rate = float(getattr(value, "Rate", 0) or 0)
        if rate <= 0:
            continue
        signals[name] = Signal(
            data=np.atleast_1d(np.asarray(value.data, dtype=float)).ravel(),
            rate=rate,
            units=str(getattr(value, "Units", "")),
            description=str(getattr(value, "Description", "")),
        )
    if not signals:
        raise RecordingError(f"{path.name}: no parameters found")
    return Recording(path.stem, tail, recorded_at, signals)
