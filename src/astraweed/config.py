"""Typed configuration loaded from YAML + environment variables."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from .models import Stage


class Range(BaseModel):
    min: float
    max: float

    def mid(self) -> float:
        return (self.min + self.max) / 2

    def contains(self, v: float) -> bool:
        return self.min <= v <= self.max


class StageTargets(BaseModel):
    """Agronomic targets ASTRA steers towards. Not hard limits."""

    photoperiod_h: float = 18
    light_pct: int = 60
    air_temp_c: Range = Range(min=23, max=27)
    humidity_pct: Range = Range(min=55, max=70)
    vpd_kpa: Range = Range(min=0.8, max=1.2)
    water_temp_c: Range = Range(min=18, max=21)
    ph: Range = Range(min=5.7, max=6.1)
    ec_ms: Range = Range(min=1.0, max=1.6)


class Limits(BaseModel):
    """Hard limits. The safety envelope enforces these regardless of what the model says."""

    air_temp_c: Range = Range(min=15, max=32)
    humidity_pct: Range = Range(min=30, max=80)
    water_temp_c: Range = Range(min=15, max=24)
    ph: Range = Range(min=5.2, max=6.8)
    ec_ms: Range = Range(min=0.2, max=2.6)
    min_water_level_pct: float = 25
    max_dose_ml_per_call: float = 10
    max_dose_ml_per_hour: float = 30
    max_ph_ml_per_hour: float = 8
    max_topoff_l_per_hour: float = 6
    min_seconds_between_light_toggles: int = 600
    max_light_pct: int = 100


class AstraSettings(BaseModel):
    """How AstraWeed uses OpenAI GPT-6.3 Astra (`gpt-6.3-astra`)."""

    model: str = "gpt-6.3-astra"
    base_url: str = "https://api.openai.com/v1"
    api_key_env: str = "OPENAI_API_KEY"
    think_every_s: int = 600
    timeout_s: float = 90
    max_tool_calls: int = 8
    # reasoning effort: cheap and fast for routine cycles, deeper when something is wrong
    effort_routine: str = "low"
    effort_escalated: str = "high"
    vision: bool = True          # canopy photo every cycle
    audio: bool = True           # 5 s microphone clip: pumps, air stone, fans
    daily_review: bool = True    # 24 h time-lapse read with the video_read tool
    daily_review_hour: int = 0   # local hour (default: right after lights-off in veg)
    daily_review_effort: str = "high"
    # USD per 1M tokens, standard short-context rates for gpt-6.3-astra
    price_input: float = 8.0
    price_cached_input: float = 0.40
    price_output: float = 40.0

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env)


class HardwareSettings(BaseModel):
    backend: str = "sim"  # sim | pi
    relay_pins: dict[str, int] = Field(
        default_factory=lambda: {
            "light": 17, "fan": 27, "exhaust": 22, "humidifier": 23,
            "dehumidifier": 24, "air_pump": 25, "circulation_pump": 5,
            "dose_a": 6, "dose_b": 16, "ph_down": 19, "ph_up": 26, "topoff": 21,
        }
    )
    pwm_pins: dict[str, int] = Field(default_factory=lambda: {"light": 12, "fan": 18, "exhaust": 13})
    pump_ml_per_s: float = 1.1
    topoff_l_per_min: float = 1.5
    camera_index: int = 0
    reservoir_liters: float = 60


class TentSettings(BaseModel):
    name: str = "Tent 2"
    system: str = "RDWC · 3 sites + control bucket"
    strain: str = "Donutz Triploid"
    stage: Stage = Stage.VEG
    week: int = 1
    lights_on_hour: int = 6
    tick_s: float = 5
    db_path: str = "data/astraweed.db"
    snapshot_dir: str = "data/snapshots"


class Config(BaseModel):
    tent: TentSettings = TentSettings()
    astra: AstraSettings = AstraSettings()
    hardware: HardwareSettings = HardwareSettings()
    limits: Limits = Limits()
    stages: dict[Stage, StageTargets] = Field(default_factory=dict)

    def targets(self, stage: Stage | None = None) -> StageTargets:
        return self.stages.get(stage or self.tent.stage, StageTargets())


def load_config(path: str | os.PathLike | None = None) -> Config:
    path = Path(path or os.environ.get("ASTRAWEED_CONFIG", "config/astraweed.yaml"))
    data: dict = {}
    if path.exists():
        data = yaml.safe_load(path.read_text()) or {}
        profiles = path.parent / "grow_profiles.yaml"
        if "stages" not in data and profiles.exists():
            data["stages"] = yaml.safe_load(profiles.read_text()) or {}
    if os.environ.get("ASTRAWEED_BACKEND"):
        data.setdefault("hardware", {})["backend"] = os.environ["ASTRAWEED_BACKEND"]
    if os.environ.get("OPENAI_BASE_URL"):
        data.setdefault("astra", {})["base_url"] = os.environ["OPENAI_BASE_URL"]
    if os.environ.get("ASTRA_MODEL"):
        data.setdefault("astra", {})["model"] = os.environ["ASTRA_MODEL"]
    return Config.model_validate(data)
