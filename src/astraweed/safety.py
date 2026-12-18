"""Safety envelope.

The LLM proposes, the envelope disposes. Every action - from ASTRA, from the operator,
from a schedule - passes through `SafetyEnvelope.check()` before any relay moves.
Reflexes run every tick, need no network and cannot be disabled by the model.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass

from .config import Limits
from .models import Action, Telemetry, Verdict

HOUR = 3600.0


@dataclass
class _Entry:
    ts: float
    amount: float


class Ledger:
    """Rolling one-hour budget for anything that accumulates (ml of acid, liters of water...)."""

    def __init__(self) -> None:
        self._q: dict[str, deque[_Entry]] = {}

    def used(self, key: str, now: float) -> float:
        q = self._q.setdefault(key, deque())
        while q and now - q[0].ts > HOUR:
            q.popleft()
        return sum(e.amount for e in q)

    def add(self, key: str, amount: float, now: float) -> None:
        self._q.setdefault(key, deque()).append(_Entry(now, amount))


class SafetyEnvelope:
    def __init__(self, limits: Limits, clock=time.time):
        self.lim = limits
        self.clock = clock
        self.ledger = Ledger()
        self._last_light_toggle = 0.0
        self._light_state: bool | None = None

    # ----------------------------------------------------------------- gate
    def check(self, a: Action, t: Telemetry, lights_should_be_on: bool) -> Verdict:
        now, lim, args = self.clock(), self.lim, dict(a.args)
        notes: list[str] = []

        def deny(msg: str) -> Verdict:
            return Verdict(a, False, args, notes + [msg])

        for k in ("intensity_pct", "speed_pct"):
            if k in args:
                v = int(max(0, min(100, args[k])))
                if v != args[k]:
                    notes.append(f"{k} clamped to {v}")
                args[k] = v

        if a.tool == "set_light":
            if args["on"] and not lights_should_be_on and a.source != "operator":
                return deny("lights-on refused: dark period of the photoperiod")
            if args["on"] and t.air_temp_c >= lim.air_temp_c.max:
                return deny(f"lights-on refused: air {t.air_temp_c}°C ≥ hard max")
            args["intensity_pct"] = min(args["intensity_pct"], lim.max_light_pct)
            toggling = self._light_state is not None and args["on"] != self._light_state
            if toggling and now - self._last_light_toggle < lim.min_seconds_between_light_toggles \
                    and a.source not in ("reflex", "schedule"):
                return deny("light toggle rate-limited (protects driver and plants)")
            if toggling or self._light_state is None:
                self._last_light_toggle = now
            self._light_state = args["on"]

        elif a.tool == "dose_nutrients":
            if t.water_level_pct < lim.min_water_level_pct:
                return deny("dosing refused: reservoir too low")
            if t.ec_ms >= lim.ec_ms.max - 0.1:
                return deny(f"dosing refused: EC {t.ec_ms} already near hard max")
            args["ml"] = self._budget("nutrients", min(args["ml"], lim.max_dose_ml_per_call),
                                      lim.max_dose_ml_per_hour, now, notes)
            if args["ml"] <= 0:
                return deny("hourly nutrient budget exhausted")

        elif a.tool == "adjust_ph":
            if args["direction"] == "down" and t.ph <= lim.ph.min + 0.2:
                return deny(f"pH-down refused: pH {t.ph} already low")
            if args["direction"] == "up" and t.ph >= lim.ph.max - 0.2:
                return deny(f"pH-up refused: pH {t.ph} already high")
            args["ml"] = self._budget("ph", min(args["ml"], lim.max_ph_ml_per_hour / 2),
                                      lim.max_ph_ml_per_hour, now, notes)
            if args["ml"] <= 0:
                return deny("hourly pH budget exhausted")

        elif a.tool == "top_off":
            if t.water_level_pct >= 97:
                return deny("top-off refused: reservoir full")
            args["liters"] = self._budget("water", args["liters"], lim.max_topoff_l_per_hour, now, notes)
            if args["liters"] <= 0:
                return deny("hourly top-off budget exhausted")

        elif a.tool == "set_air_pump" and not args["on"] and a.source != "operator":
            return deny("air pump stays on: dissolved oxygen is non-negotiable in DWC")

        elif a.tool == "set_humidifier" and args["on"] and t.humidity_pct >= lim.humidity_pct.max:
            return deny("humidifier refused: RH at hard max")

        return Verdict(a, True, args, notes)

    def _budget(self, key: str, want: float, per_hour: float, now: float, notes: list[str]) -> float:
        left = max(0.0, per_hour - self.ledger.used(key, now))
        got = round(min(want, left), 2)
        if got < want:
            notes.append(f"{key} trimmed {want}→{got} (hourly budget)")
        if got > 0:
            self.ledger.add(key, got, now)
        return got

    # ----------------------------------------------------------------- reflexes
    def reflexes(self, t: Telemetry) -> list[Action]:
        """Deterministic, offline reactions to dangerous states. Run every tick."""
        lim, out = self.lim, []
        if t.air_temp_c >= lim.air_temp_c.max + 3:
            out += [Action("set_light", {"on": False, "intensity_pct": 0}, "reflex", "critical heat"),
                    Action("set_exhaust", {"speed_pct": 100}, "reflex", "critical heat")]
        elif t.air_temp_c >= lim.air_temp_c.max:
            out += [Action("set_exhaust", {"speed_pct": 100}, "reflex", "heat"),
                    Action("set_light", {"on": t.light_on, "intensity_pct": min(t.light_pct, 50)},
                           "reflex", "heat: dim")]
        if t.humidity_pct >= lim.humidity_pct.max:
            out += [Action("set_humidifier", {"on": False}, "reflex", "RH high"),
                    Action("set_dehumidifier", {"on": True}, "reflex", "RH high"),
                    Action("set_exhaust", {"speed_pct": max(t.exhaust_pct, 80)}, "reflex", "RH high")]
        elif t.humidity_pct <= lim.humidity_pct.min and t.dehumidifier_on:
            out.append(Action("set_dehumidifier", {"on": False}, "reflex", "RH low"))
        if t.water_level_pct < lim.min_water_level_pct / 2 and t.circulation_pump_on:
            out.append(Action("set_circulation_pump_off", {}, "reflex", "pump dry-run protection"))
        if not t.air_pump_on:
            out.append(Action("set_air_pump", {"on": True}, "reflex", "DO protection"))
        return out

    def alarms(self, t: Telemetry) -> list[str]:
        lim, a = self.lim, []
        for name, val, rng in (("air_temp_c", t.air_temp_c, lim.air_temp_c),
                               ("humidity_pct", t.humidity_pct, lim.humidity_pct),
                               ("water_temp_c", t.water_temp_c, lim.water_temp_c),
                               ("ph", t.ph, lim.ph), ("ec_ms", t.ec_ms, lim.ec_ms)):
            if not rng.contains(val):
                a.append(f"{name}={val} outside hard range {rng.min}–{rng.max}")
        if t.water_level_pct < lim.min_water_level_pct:
            a.append(f"reservoir low: {t.water_level_pct}%")
        return a
