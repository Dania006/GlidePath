"""The written limits that the rules apply.

Kept apart from the rules so that the API can show them without loading numpy or scipy.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files

import yaml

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


def load_limits(text: str | None = None) -> dict[str, Limits]:
    raw = yaml.safe_load(text or files(__package__).joinpath("limits.yaml").read_text())
    out = {}
    for key, v in raw.items():
        values = tuple(float(x) for x in v.pop("limits", ()))
        out[key] = Limits(key=key, limits=values, **v)
    return out
