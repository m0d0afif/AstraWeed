from astraweed.config import Limits
from astraweed.models import Action, Telemetry
from astraweed.safety import SafetyEnvelope


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def env():
    c = Clock()
    return SafetyEnvelope(Limits(), clock=c), c


def test_lights_refused_at_night():
    e, _ = env()
    v = e.check(Action("set_light", {"on": True, "intensity_pct": 60}), Telemetry(), lights_should_be_on=False)
    assert not v.allowed and "dark period" in v.notes[-1]


def test_operator_can_override_night():
    e, _ = env()
    v = e.check(Action("set_light", {"on": True, "intensity_pct": 60}, "operator"), Telemetry(), False)
    assert v.allowed


def test_percent_clamped():
    e, _ = env()
    v = e.check(Action("set_exhaust", {"speed_pct": 180}), Telemetry(), True)
    assert v.allowed and v.final_args["speed_pct"] == 100


def test_hourly_dose_budget():
    e, c = env()
    t = Telemetry(ec_ms=1.0, water_level_pct=80)
    total = 0.0
    for _ in range(6):
        v = e.check(Action("dose_nutrients", {"part": "A", "ml": 10}), t, True)
        total += v.final_args["ml"] if v.allowed else 0
    assert total == Limits().max_dose_ml_per_hour
    c.t += 3601
    assert e.check(Action("dose_nutrients", {"part": "A", "ml": 5}), t, True).allowed


def test_no_dosing_on_low_reservoir():
    e, _ = env()
    v = e.check(Action("dose_nutrients", {"part": "B", "ml": 2}), Telemetry(water_level_pct=10), True)
    assert not v.allowed


def test_ph_down_refused_when_already_low():
    e, _ = env()
    v = e.check(Action("adjust_ph", {"direction": "down", "ml": 1}), Telemetry(ph=5.3), True)
    assert not v.allowed


def test_air_pump_cannot_be_disabled_by_model():
    e, _ = env()
    assert not e.check(Action("set_air_pump", {"on": False}), Telemetry(), True).allowed


def test_heat_reflex():
    e, _ = env()
    acts = e.reflexes(Telemetry(air_temp_c=36, light_on=True, light_pct=80))
    tools = {(a.tool, tuple(sorted(a.args.items()))) for a in acts}
    assert ("set_light", (("intensity_pct", 0), ("on", False))) in tools
    assert any(a.tool == "set_exhaust" and a.args["speed_pct"] == 100 for a in acts)


def test_light_toggle_rate_limit():
    e, c = env()
    t = Telemetry()
    assert e.check(Action("set_light", {"on": True, "intensity_pct": 50}), t, True).allowed
    c.t += 10
    assert not e.check(Action("set_light", {"on": False, "intensity_pct": 0}), t, True).allowed
    c.t += 700
    assert e.check(Action("set_light", {"on": False, "intensity_pct": 0}), t, True).allowed
