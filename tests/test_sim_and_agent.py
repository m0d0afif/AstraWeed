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
    assert cfg.targets().ph.min == 5.7 and cfg.astra.model == "gpt-6.3-astra"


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
    """A mock GPT-6.3 Astra endpoint that replays scripted assistant messages."""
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
    assert seen[0]["model"] == "gpt-6.3-astra"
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


@pytest.mark.asyncio
async def test_effort_escalates_and_media_attached():
    cfg = load_config("config/astraweed.yaml")
    client, seen = _fake_astra([
        {"role": "assistant", "content": "ok"},
        {"role": "assistant", "content": "ok"},
    ])
    agent = AstraAgent(cfg, client)
    sim = TentSimulator(seed=6)
    t = sim.read()

    async def ex(a):  # pragma: no cover - no tool calls in this script
        raise AssertionError

    await agent.think(t, [], [], ex, photo=b"\xff\xd8jpeg", audio=b"RIFFwav")
    await agent.think(t, [], [], ex, escalate=True)
    assert seen[0]["reasoning_effort"] == "low" and seen[1]["reasoning_effort"] == "high"
    kinds = [p["type"] for p in seen[0]["messages"][1]["content"]]
    assert kinds == ["text", "image_url", "text", "input_audio"]
    assert all(t["function"]["strict"] for t in seen[0]["tools"])


def test_usage_cost_from_api_response():
    from astraweed.brain.cost import estimate, usage_from_chat

    a = Config().astra
    u = usage_from_chat({"prompt_tokens": 3000, "completion_tokens": 800,
                         "prompt_tokens_details": {"cached_tokens": 1800},
                         "completion_tokens_details": {"reasoning_tokens": 300}}, a)
    assert u.cost_usd == pytest.approx((1200 * 8 + 1800 * 0.4 + 800 * 40) / 1e6)
    assert estimate(a)["cycles_per_day"] == 144


@pytest.mark.asyncio
async def test_daily_review_uses_video_read(tmp_path):
    from astraweed.brain.daily_review import DailyReviewer

    seen = []

    def handler(req: httpx.Request):
        seen.append(req)
        if req.url.path.endswith("/files"):
            return httpx.Response(200, json={"id": "file-123"})
        return httpx.Response(200, json={"output": [{"type": "message", "content": [
            {"type": "output_text", "text": "Leaves praying at 14:00, slight droop after lights-off."}]}],
            "usage": {"input_tokens": 40000, "output_tokens": 5000}})

    clip = tmp_path / "t.mp4"
    clip.write_bytes(b"\x00" * 64)
    rv = await DailyReviewer(Config(), httpx.AsyncClient(transport=httpx.MockTransport(handler))).review(
        str(clip), "- note")
    body = json.loads(seen[1].content)
    assert body["model"] == "gpt-6.3-astra"
    assert body["tools"] == [{"type": "video_read", "execution": "server"}]
    assert body["input"][0]["content"][0] == {"type": "input_video_reference", "execution": "server",
                                              "file_id": "file-123"}
    assert "droop" in rv.text and rv.usage.cost_usd > 0
