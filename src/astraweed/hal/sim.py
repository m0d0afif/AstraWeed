"""A small physical model of a grow tent, so ASTRA can be developed with no hardware.

It is not a botanical simulation. It is a first-order model with enough cause and effect
(lights heat the tent, exhaust pulls heat and moisture out, plants drink and shift pH/EC)
for the agent and the safety envelope to be exercised realistically.
"""
from __future__ import annotations

import random
import time

from ..models import Telemetry
from .base import Hardware


class TentSimulator(Hardware):
    def __init__(self, reservoir_l: float = 60, room_temp_c: float = 21, room_rh: float = 45,
                 seed: int | None = None, time_scale: float = 1.0):
        self.rng = random.Random(seed)
        self.room_t, self.room_rh = room_temp_c, room_rh
        self.res_l = reservoir_l
        self.scale = time_scale
        self.s = Telemetry(air_temp_c=room_temp_c + 2, humidity_pct=55, water_temp_c=19.5,
                           ph=5.9, ec_ms=1.3, water_level_pct=92, light_on=True, light_pct=60,
                           fan_pct=40, exhaust_pct=30)
        self.water_l = reservoir_l * self.s.water_level_pct / 100
        self._last = time.monotonic()
        self.plant_mass = 1.0  # grows slowly; drives transpiration and nutrient uptake

    # ------------------------------------------------------------------ physics
    def step(self, dt_s: float) -> None:
        s, h = self.s, dt_s / 3600.0  # h = hours elapsed
        light_w = (s.light_pct / 100) * 240 if s.light_on else 0
        # air temperature: light heats, exhaust couples to the room
        exch = 0.15 + 1.6 * s.exhaust_pct / 100
        s.air_temp_c += h * (light_w * 0.045 - exch * (s.air_temp_c - self.room_t) * 2.2)
        # humidity: transpiration adds, exhaust removes, (de)humidifier push
        transp = (0.6 + 1.2 * light_w / 240) * self.plant_mass
        s.humidity_pct += h * (transp * 9 - exch * (s.humidity_pct - self.room_rh) * 2.5
                               + (25 if s.humidifier_on else 0) - (22 if s.dehumidifier_on else 0))
        # water: drinks, warms towards air, pH drifts up, EC concentrates as water leaves
        drink_l = h * 0.09 * transp
        self.water_l = max(0.0, self.water_l - drink_l)
        s.water_temp_c += h * 0.35 * (s.air_temp_c - 2.5 - s.water_temp_c)
        s.ph += h * (0.05 * self.plant_mass) + self.rng.gauss(0, 0.002)
        s.ec_ms += h * (0.01 - 0.02 * self.plant_mass * 0.5) + drink_l / max(self.water_l, 1) * s.ec_ms * 0.3
        s.co2_ppm += h * (-60 * light_w / 240 + exch * (430 - s.co2_ppm) * 3)
        self.plant_mass += h * 0.004 * (1 if s.light_on else 0.2)
        # sensor noise + clamps
        s.air_temp_c += self.rng.gauss(0, 0.03)
        s.humidity_pct = min(99, max(10, s.humidity_pct + self.rng.gauss(0, 0.1)))
        s.ec_ms = max(0.0, s.ec_ms)
        s.water_level_pct = round(100 * self.water_l / self.res_l, 1)
        s.dissolved_o2_mgl = round(8.5 - 0.18 * (s.water_temp_c - 18) - (0 if s.air_pump_on else 3), 2)

    def advance(self, seconds: float, step: float = 10) -> None:
        """Fast-forward simulated time (used by tests and the demo)."""
        while seconds > 0:
            d = min(step, seconds)
            self.step(d)
            seconds -= d

    # ------------------------------------------------------------------ Hardware API
    def read(self) -> Telemetry:
        now = time.monotonic()
        self.step((now - self._last) * self.scale)
        self._last = now
        s = self.s
        return Telemetry(**{**s.__dict__, "ts": time.time(),
                            "air_temp_c": round(s.air_temp_c, 2), "humidity_pct": round(s.humidity_pct, 1),
                            "water_temp_c": round(s.water_temp_c, 2), "ph": round(s.ph, 2),
                            "ec_ms": round(s.ec_ms, 2), "co2_ppm": round(s.co2_ppm)})

    def set_light(self, on: bool, pct: int) -> None:
        self.s.light_on, self.s.light_pct = on, pct

    def set_fan(self, pct: int) -> None:
        self.s.fan_pct = pct

    def set_exhaust(self, pct: int) -> None:
        self.s.exhaust_pct = pct

    def set_humidifier(self, on: bool) -> None:
        self.s.humidifier_on = on

    def set_dehumidifier(self, on: bool) -> None:
        self.s.dehumidifier_on = on

    def set_air_pump(self, on: bool) -> None:
        self.s.air_pump_on = on

    def set_circulation_pump(self, on: bool) -> None:
        self.s.circulation_pump_on = on

    def dose(self, channel: str, ml: float) -> None:
        vol = max(self.water_l, 1)
        if channel == "ph_down":
            self.s.ph -= 0.9 * ml / vol * 10
        elif channel == "ph_up":
            self.s.ph += 0.9 * ml / vol * 10
        elif channel in ("dose_a", "dose_b"):
            self.s.ec_ms += 0.6 * ml / vol
            self.s.ph -= 0.02 * ml / vol * 10
        else:
            raise ValueError(f"unknown dosing channel {channel!r}")

    def top_off(self, liters: float) -> None:
        before = self.water_l
        self.water_l = min(self.res_l, self.water_l + liters)
        added = self.water_l - before
        if self.water_l:
            self.s.ec_ms *= before / self.water_l  # dilution
            self.s.ph += 0.15 * added / self.water_l
