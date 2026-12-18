"""The tool surface GPT-6.3 Astra can call. This list *is* the agent's entire reach into the world."""
from __future__ import annotations

from typing import Any

_pct = {"type": "integer", "minimum": 0, "maximum": 100}


def _tool(name: str, description: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "strict": True,  # structured outputs: arguments always match the schema
            "parameters": {"type": "object", "properties": props, "required": required,
                           "additionalProperties": False},
        },
    }


TOOLS: list[dict[str, Any]] = [
    _tool("set_light", "Switch the LED fixture and set dimming. Respect the photoperiod.",
          {"on": {"type": "boolean"}, "intensity_pct": _pct}, ["on", "intensity_pct"]),
    _tool("set_fan", "Set in-tent circulation fan speed.", {"speed_pct": _pct}, ["speed_pct"]),
    _tool("set_exhaust", "Set inline exhaust fan speed. Main lever for heat and humidity.",
          {"speed_pct": _pct}, ["speed_pct"]),
    _tool("set_humidifier", "Turn the humidifier on or off.", {"on": {"type": "boolean"}}, ["on"]),
    _tool("set_dehumidifier", "Turn the dehumidifier on or off.", {"on": {"type": "boolean"}}, ["on"]),
    _tool("dose_nutrients", "Dose base nutrient part A or B into the control bucket with a peristaltic pump.",
          {"part": {"type": "string", "enum": ["A", "B"]}, "ml": {"type": "number", "minimum": 0.5}},
          ["part", "ml"]),
    _tool("adjust_ph", "Dose pH up or pH down solution into the control bucket.",
          {"direction": {"type": "string", "enum": ["up", "down"]}, "ml": {"type": "number", "minimum": 0.2}},
          ["direction", "ml"]),
    _tool("top_off", "Add fresh RO water to the reservoir.",
          {"liters": {"type": "number", "minimum": 0.2}}, ["liters"]),
    _tool("set_air_pump", "Air pump for dissolved oxygen. Turning it off is almost never correct.",
          {"on": {"type": "boolean"}}, ["on"]),
    _tool("log_note", "Write an observation to the grow journal and stream overlay. No hardware effect.",
          {"text": {"type": "string", "maxLength": 280}}, ["text"]),
]

TOOL_NAMES = {t["function"]["name"] for t in TOOLS}
