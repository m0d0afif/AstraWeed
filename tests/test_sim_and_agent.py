import json

import httpx
import pytest
from fastapi.testclient import TestClient

from astraweed.api import create_app
from astraweed.brain import AstraAgent
from astraweed.config import Config, load_config
from astraweed.controller import Controller
from astraweed.hal import TentSimulator
from astraweed.models import vpd_kpa
from astraweed.storage import Journal


def test_vpd_sane():
    assert 0.8 < vpd_kpa(25, 60) < 1.3
    assert vpd_kpa(25, 99) < vpd_kpa(25, 40)


def test_profiles_load():
    cfg = load_config("config/astraweed.yaml")
    assert cfg.targets().ph.min == 5.7 and cfg.astra.model == "gpt-astra-6.3"


def test_exhaust_cools_simulated_tent():
    hot, cool = TentSimulator(seed=1), TentSimulator(seed=1)
    hot.set_exhaust(0)
    cool.set_exhaust(100)
    hot.advance(3 * 3600)
    cool.advance(3 * 3600)
    assert cool.s.air_temp_c < hot.s.air_temp_c


def test_ph_down_lowers_ph():
    sim = TentSimulator(seed=2)
    before = sim.s.ph
    sim.dose("ph_down", 3)
    assert sim.s.ph < before


def _fake_astra(script):
    """A mock GPT ASTRA 6.3 endpoint that replays scripted assistant messages."""
    calls = iter(script)
    seen = []

    def handler(req: httpx.Request):
        body = json.loads(req.content)
        seen.append(body)
        return httpx.Response(200, json={"choices": [{"message": next(calls)}]})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler)), seen


def _call(i, name, **args):
    return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


@pytest.mark.asyncio
async def test_agent_tool_loop_and_safety_feedback():
    cfg = load_config("config/astraweed.yaml")
    client, seen = _fake_astra([
        {"role": "assistant", "content": None, "tool_calls": [
            _call(1, "set_exhaust", speed_pct=70),
            _call(2, "set_air_pump", on=False),  # must be refused
            _call(3, "log_note", text="Raised exhaust; VPD drifting low.")]},
        {"role": "assistant", "content": "done"},
    ])
    sim = TentSimulator(seed=3)
    ctl = Controller(cfg, sim, Journal(":memory:"), brain=AstraAgent(cfg, client))
    await ctl.tick()
    d = await ctl.think(force=True)

    assert sim.s.exhaust_pct == 70
    assert sim.s.air_pump_on is True
    assert [v.allowed for v in d.verdicts] == [True, False, True]
    assert d.summary == "Raised exhaust; VPD drifting low."
    assert seen[0]["model"] == "gpt-astra-6.3"
    tool_msgs = [m for m in seen[1]["messages"] if m["role"] == "tool"]
    assert json.loads(tool_msgs[1]["content"])["ok"] is False


@pytest.mark.asyncio
async def test_brain_failure_falls_back_to_autopilot():
    cfg = Config()

    class Broken:
        name = "broken"

        async def think(self, *a, **k):
            raise RuntimeError("model offline")

    ctl = Controller(cfg, TentSimulator(seed=4), Journal(":memory:"), brain=Broken())
    await ctl.tick()
    d = await ctl.think(force=True)
    assert d.model == "autopilot"


def test_api_status_and_operator_guard(monkeypatch):
    monkeypatch.setenv("ASTRA_OPERATOR_TOKEN", "s3cret")
    ctl = Controller(Config(), TentSimulator(seed=5), Journal(":memory:"))
    with TestClient(create_app(ctl, run_loop=False)) as c:
        assert c.get("/api/status").status_code == 200
        body = {"tool": "set_fan", "args": {"speed_pct": 55}}
        assert c.post("/api/action", json=body).status_code == 401
        r = c.post("/api/action", json=body, headers={"Authorization": "Bearer s3cret"})
        assert r.json()["allowed"] and ctl.hw.s.fan_pct == 55
