"""Core data types shared by every layer of AstraWeed."""
from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Stage(str, Enum):
    SEEDLING = "seedling"
    VEG = "veg"
    FLOWER = "flower"
    FLUSH = "flush"
    DRY = "dry"


def vpd_kpa(air_c: float, rh: float, leaf_offset_c: float = -1.5) -> float:
    """Leaf vapour-pressure deficit (kPa), Tetens equation."""

    def svp(t: float) -> float:
        return 0.6108 * math.exp(17.27 * t / (t + 237.3))

    leaf = air_c + leaf_offset_c
    return round(max(0.0, svp(leaf) - svp(air_c) * rh / 100.0), 3)


@dataclass
class Telemetry:
    """One snapshot of the tent. Units are SI except where named."""

    ts: float = field(default_factory=time.time)
    air_temp_c: float = 24.0
    humidity_pct: float = 60.0
    co2_ppm: float = 450.0
    water_temp_c: float = 20.0
    ph: float = 5.9
    ec_ms: float = 1.2
    water_level_pct: float = 90.0
    dissolved_o2_mgl: float | None = None
    light_on: bool = True
    light_pct: int = 0
    fan_pct: int = 0
    exhaust_pct: int = 0
    humidifier_on: bool = False
    dehumidifier_on: bool = False
    air_pump_on: bool = True
    circulation_pump_on: bool = True

    @property
    def vpd(self) -> float:
        return vpd_kpa(self.air_temp_c, self.humidity_pct)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["vpd_kpa"] = self.vpd
        return d


@dataclass
class Action:
    """A single actuator command, either from the agent or from a reflex."""

    tool: str
    args: dict[str, Any]
    source: str = "astra"  # astra | reflex | operator | schedule
    reason: str = ""


@dataclass
class Verdict:
    """What the safety envelope did with an action."""

    action: Action
    allowed: bool
    final_args: dict[str, Any]
    notes: list[str] = field(default_factory=list)


@dataclass
class Decision:
    """One full reasoning cycle of the ASTRA agent."""

    ts: float
    summary: str
    actions: list[Action]
    verdicts: list[Verdict] = field(default_factory=list)
    model: str = ""
    latency_s: float = 0.0
    effort: str = ""
    usage: "Usage | None" = None


@dataclass
class Usage:
    """Token accounting for one decision, as reported by the API."""

    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, other: "Usage") -> None:
        self.input_tokens += other.input_tokens
        self.cached_tokens += other.cached_tokens
        self.output_tokens += other.output_tokens
        self.reasoning_tokens += other.reasoning_tokens
        self.cost_usd = round(self.cost_usd + other.cost_usd, 6)
