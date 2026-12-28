import numpy as np
import pytest

from glidepath.detection.rules import RULES, detect, load_limits


def found(flight):
    return {e.rule: e for e in detect(flight)}


def test_clean_flight_has_no_events(fly):
    assert found(fly()) == {}


@pytest.mark.parametrize(
    ("faults", "rule", "severity", "value", "tolerance"),
    [
        ({"touchdown_g": 1.7}, "hard_landing", "low", 1.7, 0.01),
        ({"touchdown_g": 2.3}, "hard_landing", "high", 2.3, 0.01),
        ({"speed_excess": 17}, "approach_fast", "medium", 17, 2),
        ({"glideslope_dots": 1.7}, "approach_glideslope", "medium", 1.7, 0.2),
        ({"glideslope_dots": -2.4}, "approach_glideslope", "high", 2.4, 0.2),
        ({"bank": 12}, "approach_bank", "medium", 12, 1.5),
        ({"sink_extra": 700}, "approach_sink_rate", "medium", 1350, 40),
        ({"flaps_at": 650}, "late_flaps", "medium", 650, 15),
        ({"flare_seconds": 13}, "long_flare", "medium", 13, 1),
        ({"go_around": True}, "go_around", "medium", 400, 15),
        ({"engine_out": 3}, "engine_shutdown", "high", 10, 1),
    ],
)
def test_fault_is_found(fly, faults, rule, severity, value, tolerance):
    events = found(fly(**faults))
    assert rule in events
    assert events[rule].severity == severity
    assert events[rule].value == pytest.approx(value, abs=tolerance)


def test_just_inside_the_limits_is_quiet(fly):
    assert found(fly(touchdown_g=1.55, glideslope_dots=0.7, sink_extra=250)) == {}


def test_unstable_approach_names_what_failed(fly):
    event = found(fly(glideslope_dots=1.7, bank=12))["unstable_approach"]
    assert event.detail == "glideslope, bank"
    assert event.severity == "medium"


def test_trouble_fixed_before_500_ft_is_not_unstable(fly):
    events = found(fly(flaps_at=650))
    assert "late_flaps" in events
    assert "unstable_approach" not in events


def test_engine_event_names_the_engine(fly):
    events = [e for e in detect(fly(engine_out=2)) if e.rule == "engine_shutdown"]
    assert [e.detail for e in events] == ["engine 2"]


def test_event_times_are_inside_the_flight(fly):
    f = fly(speed_excess=25, touchdown_g=2.0, bank=16, go_around=True)
    for e in detect(f):
        assert 0 <= e.start <= e.peak_at <= e.end <= f.t[-1] + 1


def test_missing_parameters_are_not_reported_as_problems(fly):
    f = fly()
    for name in ("gls", "loc", "flap", "shaker", "windshear", "cas_max", "n2_1"):
        f.x[name] = np.full(f.t.size, np.nan)
    assert detect(f) == []


def test_every_rule_has_limits():
    limits = load_limits()
    assert set(RULES) | {"unstable_approach"} == set(limits)
    for lim in limits.values():
        assert list(lim.limits) == sorted(lim.limits, reverse=lim.descending)
