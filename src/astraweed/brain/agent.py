"""The ASTRA agent loop: context in, tool calls out, safety verdicts fed back to the model."""
from __future__ import annotations

import base64
import json
import logging
import time
from typing import Awaitable, Callable, Protocol

import httpx

from ..config import Config
from ..models import Action, Decision, Telemetry, Verdict
from .prompt import SYSTEM, build_context
from .tools import TOOL_NAMES, TOOLS

log = logging.getLogger("astra.brain")

Executor = Callable[[Action], Awaitable[Verdict]]


class Brain(Protocol):
    name: str

    async def think(self, t: Telemetry, history: list[dict], notes: list[str],
                    execute: Executor, photo: bytes | None = None) -> Decision: ...


class AstraAgent:
    """Talks to GPT ASTRA 6.3 over any OpenAI-compatible /chat/completions endpoint."""

    def __init__(self, cfg: Config, client: httpx.AsyncClient | None = None):
        self.cfg = cfg
        self.name = cfg.astra.model
        self.client = client or httpx.AsyncClient(timeout=cfg.astra.timeout_s)

    async def _complete(self, messages: list[dict]) -> dict:
        a = self.cfg.astra
        r = await self.client.post(
            f"{a.base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {a.api_key or ''}"},
            json={"model": a.model, "temperature": a.temperature, "messages": messages,
                  "tools": TOOLS, "tool_choice": "auto"},
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]

    async def think(self, t, history, notes, execute, photo=None) -> Decision:
        t0 = time.monotonic()
        user: list[dict] | str = build_context(self.cfg, t, history, notes)
        if photo and self.cfg.astra.vision:
            b64 = base64.b64encode(photo).decode()
            user = [{"type": "text", "text": user},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]
        messages: list[dict] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
        actions: list[Action] = []
        verdicts: list[Verdict] = []
        summary = ""

        for _ in range(self.cfg.astra.max_tool_calls):
            msg = await self._complete(messages)
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                summary = summary or msg.get("content") or ""  # the journal note wins
                break
            for c in calls:
                name = c["function"]["name"]
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                if name not in TOOL_NAMES:
                    result = {"ok": False, "error": f"unknown tool {name}"}
                else:
                    act = Action(name, args, "astra")
                    v = await execute(act)
                    actions.append(act)
                    verdicts.append(v)
                    if name == "log_note":
                        summary = args.get("text", summary)
                    result = {"ok": v.allowed, "applied": v.final_args, "notes": v.notes}
                messages.append({"role": "tool", "tool_call_id": c.get("id", name),
                                 "content": json.dumps(result)})
        return Decision(time.time(), summary, actions, verdicts, self.name, time.monotonic() - t0)


class Autopilot:
    """Deterministic fallback brain. Used when the model is unreachable or no API key is set."""

    name = "autopilot"

    def __init__(self, cfg: Config):
        self.cfg = cfg

    async def think(self, t, history, notes, execute, photo=None) -> Decision:
        tg, acts = self.cfg.targets(), []
        if t.vpd > tg.vpd_kpa.max or t.air_temp_c > tg.air_temp_c.max:
            acts.append(Action("set_exhaust", {"speed_pct": min(100, t.exhaust_pct + 15)}, "astra"))
        elif t.vpd < tg.vpd_kpa.min or t.air_temp_c < tg.air_temp_c.min:
            acts.append(Action("set_exhaust", {"speed_pct": max(15, t.exhaust_pct - 10)}, "astra"))
        if t.humidity_pct < tg.humidity_pct.min:
            acts.append(Action("set_humidifier", {"on": True}, "astra"))
        elif t.humidity_pct > tg.humidity_pct.mid() and t.humidifier_on:
            acts.append(Action("set_humidifier", {"on": False}, "astra"))
        if t.ph > tg.ph.max:
            acts.append(Action("adjust_ph", {"direction": "down", "ml": 1.0}, "astra"))
        elif t.ph < tg.ph.min:
            acts.append(Action("adjust_ph", {"direction": "up", "ml": 1.0}, "astra"))
        if t.ec_ms < tg.ec_ms.min:
            acts += [Action("dose_nutrients", {"part": p, "ml": 2.0}, "astra") for p in "AB"]
        if t.water_level_pct < 70:
            acts.append(Action("top_off", {"liters": 2.0}, "astra"))
        verdicts = [await execute(a) for a in acts]
        summary = (f"autopilot: VPD {t.vpd} kPa, pH {t.ph}, EC {t.ec_ms}; "
                   f"{sum(v.allowed for v in verdicts)}/{len(verdicts)} actions applied")
        return Decision(time.time(), summary, acts, verdicts, self.name)
