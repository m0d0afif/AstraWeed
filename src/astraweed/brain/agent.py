"""The ASTRA agent loop: context in, tool calls out, safety verdicts fed back to the model.

Every routine cycle is one Chat Completions conversation with GPT-6.3 Astra:
  * system prompt + 10 strict tool schemas  -> identical prefix, served from the prompt cache
  * state JSON + canopy photo + 5 s audio    -> what the model actually reasons about
  * reasoning_effort                         -> "low" normally, "high" when alarms or refusals are active
"""
from __future__ import annotations

import base64
import json
import logging
import time
from typing import Awaitable, Callable, Protocol

import httpx

from ..config import Config
from ..models import Action, Decision, Telemetry, Usage, Verdict
from .cost import usage_from_chat
from .prompt import SYSTEM, build_context
from .tools import TOOL_NAMES, TOOLS

log = logging.getLogger("astra.brain")

Executor = Callable[[Action], Awaitable[Verdict]]


class Brain(Protocol):
    name: str

    async def think(self, t: Telemetry, history: list[dict], notes: list[str], execute: Executor,
                    photo: bytes | None = None, audio: bytes | None = None,
                    escalate: bool = False) -> Decision: ...


class AstraAgent:
    """Talks to OpenAI GPT-6.3 Astra (`gpt-6.3-astra`) over /v1/chat/completions."""

    def __init__(self, cfg: Config, client: httpx.AsyncClient | None = None):
        self.cfg = cfg
        self.name = cfg.astra.model
        self.client = client or httpx.AsyncClient(timeout=cfg.astra.timeout_s)

    async def _complete(self, messages: list[dict], effort: str) -> tuple[dict, Usage]:
        a = self.cfg.astra
        r = await self.client.post(
            f"{a.base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {a.api_key or ''}"},
            json={"model": a.model, "reasoning_effort": effort, "messages": messages,
                  "tools": TOOLS, "tool_choice": "auto", "parallel_tool_calls": True},
        )
        r.raise_for_status()
        body = r.json()
        return body["choices"][0]["message"], usage_from_chat(body.get("usage"), a)

    def _user_content(self, text: str, photo: bytes | None, audio: bytes | None) -> list[dict] | str:
        a = self.cfg.astra
        parts: list[dict] = [{"type": "text", "text": text}]
        if photo and a.vision:
            parts.append({"type": "image_url", "image_url": {
                "url": "data:image/jpeg;base64," + base64.b64encode(photo).decode(), "detail": "low"}})
        if audio and a.audio:
            parts.append({"type": "text", "text": "5 s microphone clip from inside the tent, next to the control "
                                                  "bucket: listen for the air pump hum, circulation pump, fans."})
            parts.append({"type": "input_audio", "input_audio": {
                "data": base64.b64encode(audio).decode(), "format": "wav"}})
        return parts if len(parts) > 1 else text

    async def think(self, t, history, notes, execute, photo=None, audio=None, escalate=False) -> Decision:
        t0 = time.monotonic()
        a = self.cfg.astra
        effort = a.effort_escalated if escalate else a.effort_routine
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": self._user_content(build_context(self.cfg, t, history, notes), photo, audio)},
        ]
        actions: list[Action] = []
        verdicts: list[Verdict] = []
        usage = Usage()
        summary = ""

        for _ in range(a.max_tool_calls):
            msg, u = await self._complete(messages, effort)
            usage.add(u)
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
        return Decision(time.time(), summary, actions, verdicts, self.name, time.monotonic() - t0,
                        effort=effort, usage=usage)


class Autopilot:
    """Deterministic fallback brain. Used when the model is unreachable or no API key is set."""

    name = "autopilot"

    def __init__(self, cfg: Config):
        self.cfg = cfg

    async def think(self, t, history, notes, execute, photo=None, audio=None, escalate=False) -> Decision:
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
