"""Raspberry Pi backend.

Reference wiring (see docs/HARDWARE.md):
  * SHT31 (air temp/RH) and SCD41 (CO2) on I2C
  * DS18B20 water probe on 1-Wire
  * pH + EC analog boards through an ADS1115 ADC on I2C
  * float/ultrasonic level sensor on ADS1115 A2
  * 8/16-channel opto-isolated relay board on GPIO (active-low)
  * PWM (0-10V converter) for LED driver dimming and EC fans
  * peristaltic pumps on relays, calibrated in ml/s

Libraries are imported lazily so the package installs on any machine.
"""
from __future__ import annotations

import logging
import time

from ..config import HardwareSettings
from ..models import Telemetry
from .base import Hardware

log = logging.getLogger(__name__)


class PiHardware(Hardware):
    def __init__(self, cfg: HardwareSettings):
        self.cfg = cfg
        import board  # type: ignore
        import busio  # type: ignore
        from gpiozero import OutputDevice, PWMOutputDevice  # type: ignore

        i2c = busio.I2C(board.SCL, board.SDA)
        self._sht = self._try(lambda: __import__("adafruit_sht31d").SHT31D(i2c), "SHT31")
        self._ads = self._try(lambda: self._make_ads(i2c), "ADS1115")
        self._w1 = self._try(lambda: __import__("w1thermsensor").W1ThermSensor(), "DS18B20")
        self.relays = {name: OutputDevice(pin, active_high=False, initial_value=False)
                       for name, pin in cfg.relay_pins.items()}
        self.pwm = {name: PWMOutputDevice(pin, frequency=1000) for name, pin in cfg.pwm_pins.items()}
        self.state = Telemetry()
        self.relays["air_pump"].on()
        self.relays["circulation_pump"].on()

    @staticmethod
    def _try(fn, name):
        try:
            return fn()
        except Exception as e:  # pragma: no cover - hardware specific
            log.warning("sensor %s unavailable: %s", name, e)
            return None

    @staticmethod
    def _make_ads(i2c):
        import adafruit_ads1x15.ads1115 as ADS  # type: ignore
        from adafruit_ads1x15.analog_in import AnalogIn  # type: ignore

        ads = ADS.ADS1115(i2c)
        return {"ph": AnalogIn(ads, ADS.P0), "ec": AnalogIn(ads, ADS.P1), "level": AnalogIn(ads, ADS.P2)}

    # Calibrate these three for your probes - procedure in docs/HARDWARE.md.
    @staticmethod
    def _ph_from_v(v: float) -> float:
        return round(7.0 + (2.5 - v) / 0.18, 2)

    @staticmethod
    def _ec_from_v(v: float, water_c: float) -> float:
        raw = v * 1.0
        return round(raw / (1 + 0.02 * (water_c - 25)), 2)

    @staticmethod
    def _level_from_v(v: float) -> float:
        return round(max(0, min(100, v / 3.3 * 100)), 1)

    def read(self) -> Telemetry:
        s = self.state
        s.ts = time.time()
        if self._sht:
            s.air_temp_c, s.humidity_pct = round(self._sht.temperature, 2), round(self._sht.relative_humidity, 1)
        if self._w1:
            s.water_temp_c = round(self._w1.get_temperature(), 2)
        if self._ads:
            s.ph = self._ph_from_v(self._ads["ph"].voltage)
            s.ec_ms = self._ec_from_v(self._ads["ec"].voltage, s.water_temp_c)
            s.water_level_pct = self._level_from_v(self._ads["level"].voltage)
        return Telemetry(**s.__dict__)

    def _pwm(self, name: str, pct: int) -> None:
        if name in self.pwm:
            self.pwm[name].value = pct / 100

    def set_light(self, on: bool, pct: int) -> None:
        self.relays["light"].value = on
        self._pwm("light", pct if on else 0)
        self.state.light_on, self.state.light_pct = on, pct

    def set_fan(self, pct: int) -> None:
        self.relays["fan"].value = pct > 0
        self._pwm("fan", pct)
        self.state.fan_pct = pct

    def set_exhaust(self, pct: int) -> None:
        self.relays["exhaust"].value = pct > 0
        self._pwm("exhaust", pct)
        self.state.exhaust_pct = pct

    def set_humidifier(self, on: bool) -> None:
        self.relays["humidifier"].value = on
        self.state.humidifier_on = on

    def set_dehumidifier(self, on: bool) -> None:
        self.relays["dehumidifier"].value = on
        self.state.dehumidifier_on = on

    def set_air_pump(self, on: bool) -> None:
        self.relays["air_pump"].value = on
        self.state.air_pump_on = on

    def set_circulation_pump(self, on: bool) -> None:
        self.relays["circulation_pump"].value = on
        self.state.circulation_pump_on = on

    def dose(self, channel: str, ml: float) -> None:
        self._pulse(channel, ml / self.cfg.pump_ml_per_s)

    def top_off(self, liters: float) -> None:
        self._pulse("topoff", liters / self.cfg.topoff_l_per_min * 60)

    def _pulse(self, relay: str, seconds: float) -> None:
        r = self.relays[relay]
        r.on()
        try:
            time.sleep(max(0.0, seconds))
        finally:
            r.off()

    def snapshot(self) -> bytes | None:
        try:
            import cv2  # type: ignore
        except ImportError:
            return None
        cap = cv2.VideoCapture(self.cfg.camera_index)
        ok, frame = cap.read()
        cap.release()
        if not ok:
            return None
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return buf.tobytes() if ok else None

    def record_audio(self, seconds: float = 5) -> bytes | None:
        import subprocess

        try:
            out = subprocess.run(["arecord", "-q", "-d", str(int(seconds)), "-f", "S16_LE", "-r", "16000",
                                  "-c", "1", "-t", "wav", "-"], capture_output=True, timeout=seconds + 5)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return out.stdout if out.returncode == 0 and out.stdout else None

    def close(self) -> None:
        for r in self.relays.values():
            r.off()
