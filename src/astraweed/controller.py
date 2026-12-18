"""The heartbeat. Sense -> reflex -> (every N minutes) think -> act -> journal -> broadcast."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from pathlib import Path

from .brain import AstraAgent, Autopilot, Brain
from .config import Config
from .hal import Hardware
from .models import Action, Decision, Telemetry, Verdict
from .safety import SafetyEnvelope
from .scheduler import lights_should_be_on
from .storage import Journal

log = logging.getLogger("astra.core")


class Controller:
    def __init__(self, cfg: Config, hw: Hardware, journal: Journal, brain: Brain | None = None,
                 clock=time.time):
        self.cfg, self.hw, self.journal = cfg, hw, journal
        self.envelope = SafetyEnvelope(cfg.limits, clock=clock)
        self.brain: Brain = brain or (AstraAgent(cfg) if cfg.astra.api_key else Autopilot(cfg))
        self.fallback = Autopilot(cfg)
        self.latest: Telemetry | None = None
        self.alarms: list[str] = []
        self.last_decision: Decision | None = None
        self.notes: list[str] = []
        self.paused = False
        self._last_think = 0.0
        self._subs: set[asyncio.Queue] = set()
        self._stop = asyncio.Event()

    # ----------------------------------------------------------------- pub/sub for API & overlay
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)

    def _emit(self, kind: str, payload: dict) -> None:
        for q in list(self._subs):
            if not q.full():
                q.put_nowait({"type": kind, "ts": time.time(), **payload})

    # ----------------------------------------------------------------- acting
    def _day(self) -> bool:
        return lights_should_be_on(datetime.now(), self.cfg.tent.lights_on_hour, self.cfg.targets().photoperiod_h)

    async def apply(self, a: Action) -> Verdict:
        t = self.latest or self.hw.read()
        if a.tool == "set_circulation_pump_off":  # internal reflex-only action
            self.hw.set_circulation_pump(False)
            v = Verdict(a, True, {})
        elif a.tool == "log_note":
            text = str(a.args.get("text", ""))[:280]
            self.notes.append(text)
            v = Verdict(a, True, {"text": text})
        else:
            v = self.envelope.check(a, t, self._day())
            if v.allowed:
                await asyncio.to_thread(self._dispatch, a.tool, v.final_args)
        self.journal.action(v, time.time())
        self._emit("action", {"source": a.source, "tool": a.tool, "allowed": v.allowed,
                              "args": v.final_args, "notes": v.notes, "reason": a.reason})
        log.info("%-8s %-16s %s %s %s", a.source, a.tool, "✓" if v.allowed else "✗", v.final_args,
                 "; ".join(v.notes))
        return v

    def _dispatch(self, tool: str, args: dict) -> None:
        hw = self.hw
        table = {
            "set_light": lambda: hw.set_light(bool(args["on"]), int(args["intensity_pct"])),
            "set_fan": lambda: hw.set_fan(int(args["speed_pct"])),
            "set_exhaust": lambda: hw.set_exhaust(int(args["speed_pct"])),
            "set_humidifier": lambda: hw.set_humidifier(bool(args["on"])),
            "set_dehumidifier": lambda: hw.set_dehumidifier(bool(args["on"])),
            "set_air_pump": lambda: hw.set_air_pump(bool(args["on"])),
            "dose_nutrients": lambda: hw.dose("dose_a" if args["part"] == "A" else "dose_b", float(args["ml"])),
            "adjust_ph": lambda: hw.dose("ph_down" if args["direction"] == "down" else "ph_up", float(args["ml"])),
            "top_off": lambda: hw.top_off(float(args["liters"])),
        }
        if tool not in table:
            raise ValueError(f"no dispatcher for {tool}")
        table[tool]()

    # ----------------------------------------------------------------- loop
    async def tick(self) -> Telemetry:
        t = self.hw.read()
        self.latest = t
        self.journal.telemetry(t)
        self.alarms = self.envelope.alarms(t)
        self._emit("telemetry", {"data": t.to_dict(), "alarms": self.alarms})

        for a in self.envelope.reflexes(t):
            await self.apply(a)

        day, tg = self._day(), self.cfg.targets()
        if day != t.light_on and not (day and t.air_temp_c >= self.cfg.limits.air_temp_c.max):
            await self.apply(Action("set_light", {"on": day, "intensity_pct": tg.light_pct if day else 0},
                                    "schedule", "photoperiod"))
        return t

    async def think(self, force: bool = False) -> Decision | None:
        if self.paused or self.latest is None:
            return None
        if not force and time.time() - self._last_think < self.cfg.astra.think_every_s:
            return None
        self._last_think = time.time()
        history = [{k: h[k] for k in ("ts", "air_temp_c", "humidity_pct", "vpd_kpa", "ph", "ec_ms",
                                      "water_level_pct")} for h in self.journal.recent_telemetry(60)[::5]]
        photo = await asyncio.to_thread(self.hw.snapshot)
        if photo:
            snap = Path(self.cfg.tent.snapshot_dir)
            snap.mkdir(parents=True, exist_ok=True)
            (snap / f"{int(time.time())}.jpg").write_bytes(photo)
        try:
            d = await self.brain.think(self.latest, history, self.notes, self.apply, photo)
        except Exception as e:
            log.warning("brain %s failed (%s) - falling back to autopilot", self.brain.name, e)
            d = await self.fallback.think(self.latest, history, self.notes, self.apply)
        self.last_decision = d
        self.journal.decision(d)
        self._emit("decision", {"model": d.model, "summary": d.summary, "latency_s": round(d.latency_s, 2)})
        return d

    async def run(self) -> None:
        log.info("AstraWeed online · tent=%s · brain=%s · backend=%s",
                 self.cfg.tent.name, self.brain.name, self.cfg.hardware.backend)
        while not self._stop.is_set():
            try:
                await self.tick()
                await self.think()
            except Exception:  # never let one bad tick kill the grow
                log.exception("tick failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.cfg.tent.tick_s)
            except asyncio.TimeoutError:
                pass
        self.hw.close()

    def stop(self) -> None:
        self._stop.set()
